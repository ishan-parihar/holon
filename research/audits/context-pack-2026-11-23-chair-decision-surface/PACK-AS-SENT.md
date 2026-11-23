# CONTEXT PACK — context-pack-2026-11-23-chair-decision-surface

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


# SECTION A-ASK

# FILE: docs/design/2026-11-21-automation-rearchitecture.md (lines 3687,3750)

## 5bi. Round 99: the Chair's queue, the exact decision, and why it is the Chair's

The remaining term of the success condition is `awaiting Chair 259`. This round measured it precisely
and established that nothing under the kernel's own authority can reduce it.

### The queue, measured

    grade 1  approver emp:…  1     (employees DO sign their own G1 work)
    grade 1  approver emp:…  1
    grade 2  approver chair  182
    grade 3  approver chair  77

So all 259 are grades no employee can reach. 9 active employees hold authority 1; 20 hold -1 (none).

### Why the work is G2 (round 91's chain, re-confirmed)

`task class 'X' has fewer than 3 verified successes (novel work): floor G2`. `verified_in_class` needs
three works with an `execute` output at `verified=1`; only one class in the instance has any.

### The three candidate decisions, each measured

**(a) Promote the mode.** `autonomy.mode` is `supervised` (the default). The designed ladder:

| mode | `ceo_initial_max` | `auto_promote_cap` | `widen_approver` |
|---|---|---|---|
| supervised | 1 | 2 | chair |
| delegated | 2 | 3 | ceo |
| autonomous | 2 | 4 | auto |

Moving to `delegated` gives employees G2 and routes widenings to the CEO, which would clear the 182
G2 rows (the CEO is an employee, not the Chair). `autonomous` lets earners widen themselves to G4.

**(b) Widen by hand.** `holon authority set` per approver and class — the Chair applies a widening
directly, no proposal, with a recorded reason.

**(c) Lower the floor.** `[grading] novelty_min_verified` is 3; the Chair may set it to 0 for a class
that is no longer novel.

**(d) No change.** 259 stay; the Chair signs them.

### What I checked so as NOT to recommend blind

1. **The queue is not self-feeding.** `_earned_authority` turns an earned promotion into a workflow
   proposal with `approver=decider` and `grade=max_grade`, and in `supervised` that decider is the
   Chair -- so a promotion would ADD a G2/G3 approval. Measured: **0 "Widen authority:" rows in the
   queue**, so that feedback loop is not what is filling it. The rows are operational plans.
2. **Promotion is asymptotic, not a fix.** `promote_after` is 10 clean verified successes. Milo has
   4 verified and authority -1; most employees have 0. So even the longest horizon will not lift a
   class to G1 while 4% of execute outputs are verified.
3. **The last silent failure is provably stale.** `company-kb-regrade`'s 6 failures are all
   `command_error` (`HOME: unbound variable`), the last at 2026-11-22T07:42:36Z, and the fix commit
   `04378aa` landed at 2026-11-22T12:56:34Z -- every failure PREDATES the fix. `failure_streak=0` on
   the next firing at 07:40Z. Nothing to do.
4. **A false lead I deleted.** I counted 76 enabled schedules whose template was "missing"; the query
   was NULL-inclusive, and a `wake` schedule's `template_id` is correctly NULL. Real count: **0**.

### The recommendation, in one line

The Chair's decision is `autonomy.mode = delegated`: it clears the 182 G2 rows to the CEO without
touching G3 (which the Chair should keep), and it uses a preset the kernel already ships and tests,
rather than a new mechanism.

**I did not make this change.** Widening authority is Chair-class and the approval policy is to ask
for no approval; this line is the record a decision can be taken from.

# SECTION B-STATE

# FILE: holon/execution/window.py (lines 27,266)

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


def _scalar(conn, sql: str, params: tuple = ()) -> int:
    try:
        row = conn.execute(sql, params).fetchone()
    except Exception:
        return 0
    if row is None:
        return 0
    return int(row[0] or 0)


def _rows(conn, sql: str, params: tuple = ()) -> list:
    try:
        return conn.execute(sql, params).fetchall()
    except Exception:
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
    return (f"silent failures: {silent} (unexplained runs {s.get('unexplained_runs', 0)}, "
            f"unexplained refusals {s.get('unexplained_refusals', 0)}, "
            f"stuck schedules {s.get('stuck_schedules', 0)}) -- "
            f"human interventions: {human} (awaiting Chair {h.get('awaiting_chair', 0)}, "
            f"gated {h.get('gated', 0)}, incidents {h.get('incidents', 0)}) -- "
            f"{runs} runs, {refused} refusals in the window")

# SECTION C-SURFACE

# FILE: holon/cli.py (lines 715,756)

@command("status", "any", "what needs you, and how the organization is doing", mutates=False)
def cmd_status(args, k):
    counts = k.work.counts()
    mine = k.work.awaiting_approval(vocab.CHAIR)
    delegated = [a for a in k.work.awaiting_approval(None) if a["approver"] != vocab.CHAIR]
    needs = k.work.list(status="needs_input")
    data = {**counts, "awaiting_chair": len(mine), "awaiting_delegated": len(delegated), "needs_input": len(needs),
            "audit_samples": len(k.audit_samples()), "employees": len(k.org.employees()),
            "departments": len(k.org.depts()), "auth": "configured" if k.auth.configured else "OPEN (run holon init)"}
    # The balance reading (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.1, remediation #2):
    # repair load against exploration debt, and the split they imply. It lives on THIS surface
    # because `status` is the one read surface with no exit code -- `doctor` returns 1 on an error,
    # and a reading that shares a gate with the error population is a reading the heartbeat acts
    # on. It is contained for the same reason: a source going away costs its own line, never the
    # command, and never the caller's exit code.
    try:
        from holon.integrity import balance
        data["balance"] = balance.reading(k)
        drives = balance.brief(data["balance"])
    except Exception as e:      # a report that cannot be computed is reported, not raised
        data["balance"] = None
        drives = f"drives: unreadable ({type(e).__name__}: {e})"
    # The variation ledger (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4, remediation
    # #5): what was tried, and what is still stated with nothing tried against it. It belongs on
    # THIS line because the balance reading's exploration-debt measure reads these two tables --
    # the number and the source it came from, on one surface. Contained separately from the
    # balance reading: a ledger that cannot be read must not cost the drives their line.
    try:
        from holon.execution import variation
        ledger = variation.brief(k)
    except Exception as e:      # a report that cannot be computed is reported, not raised
        ledger = f"variations: unreadable ({type(e).__name__}: {e})"
    _out(args, data, "\n".join([
        "work: " + (", ".join(f"{s}={n}" for s, n in sorted(counts["work"].items())) or "none"),
        "ready stages: " + (", ".join(f"{s}={n}" for s, n in sorted(counts["ready_stages"].items())) or "none"),
        f"awaiting YOUR approval: {len(mine)}   awaiting CEO/HOD approval: {len(delegated)}",
        f"needs your input: {len(needs)}   audit samples to judge: {data['audit_samples']}",
        f"organization: {data['departments']} departments, {data['employees']} employees · auth: {data['auth']}",
        drives, ledger]))


@command("chair-channels", "any",

# FILE: holon/cli.py (lines 764,800)

@command("digest", "chair", "what needs the Chair now, as structured rows: one per item, with the "
         "kind (decision/question/incident/notice), the id and the verb that resolves it. A "
         "channel renders these; it does not have to parse prose",
         arg("--all", action="store_true", help="everything owed, not only what the last digest covered"),
         mutates=False)
def cmd_digest(args, k):
    # The structured twin, readable. Measured live 2026-11-13: `digest_rows()` had NO
    # production caller -- it existed, it was tested, and nothing read it, so the Chair's
    # Telegram carried 36 prose lines with no button on any of them. A command is the
    # smallest thing that gives every renderer the same rows.
    #
    # CHAIR-ONLY, and that is the point: the digest is the Chair's inbox -- what the AOS
    # needs from THEM -- so an employee must not be able to read it. The adapter that draws
    # it runs as the Chair (it holds the Chair key, outside every sandbox), so it is not
    # locked out of the surface it draws.
    since = 0 if args.all else int(k._setting("notify_seq") or 0)
    rows = k.digest_rows(since)
    # "NOTHING NEEDS YOU" IS FALSE WHEN THE QUEUE IS FULL, AND THE CURSOR IS WHY. The digest is a
    # NOTIFICATION cursor -- "what is new since you last looked" -- and the adapters rely on that,
    # because a button per row is how the Chair acts. But the default view therefore goes quiet as
    # soon as the Chair has seen a row once, while the work it announced is still pending. Measured
    # live 2026-11-23: `holon status` said "awaiting YOUR approval: 246" and `holon digest` said
    # "nothing needs you" -- on the surface whose own help says it is "what needs the Chair now".
    #
    # A reader takes the sentence as "no decisions are waiting", which is the opposite of the truth,
    # and it is the exact shape as every wrong-cause defect here: a message whose literal meaning is
    # narrower than what it says. So the empty view names the queue it is not showing, through the
    # SAME derivation `holon status` uses, so the two surfaces cannot disagree about the count.
    if not rows:
        _mine = k.work.awaiting_approval(vocab.CHAIR)
        _tail = ""
        if _mine:
            _tail = (f" ({len(_mine)} decision(s) are still waiting -- `holon digest --all` "
                     f"shows what you have not seen; `holon status` counts the queue)")
        _out(args, rows, "nothing NEW needs you" + _tail)
        return
    _out(args, rows, "\n".join(r["text"] for r in rows))

# FILE: holon/cli.py (lines 3709,3802)

@command("queues", "any", "read-only depth at the five chokepoints, plus outcomes by department: the "
         "denominators every other ranking needs. It COUNTS and never writes -- an empty instance "
         "reads zero, not an error, because a chokepoint that cannot be measured is the finding",
         mutates=False)
def cmd_queues(args, k):
    """R4: the instrumentation the audits kept finding [UNCONFIRMED].

    Every ranking this programme has produced -- which ruling first, which drive is starved, whether
    the arbiter is needed -- rested on queue depth nobody had counted. This is the counter. It is
    deliberately narrow: five chokepoints, one outcome table, and an explicit statement of what it
    CANNOT see (the broker's request path is not persisted, and no table links work to a unit).
    """
    import time
    conn = k.wconn
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    now = int(time.time())

    # A staged task's live statuses are ready/claimed (the schema's CHECK forbids 'open' on a
    # staged row); an unstaged one is open. Measured on the live instance while writing the guard:
    # approve work reads 'ready', so a query counting ('open','claimed') reported 0 with two
    # approvals actually waiting on the Chair.
    # THE SAME DERIVATION `holon status` USES, BECAUSE THE LABEL NAMES THE CHAIR. This counted
    # `stage='approve' AND status IN ('ready','claimed')` -- every approve stage, whoever it is
    # assigned to -- and then printed it as "waiting on the Chair". Measured live 2026-11-23:
    # 254 by that query against 252 by `awaiting_approval(vocab.CHAIR)`, because two of them were
    # assigned to employees, who do sign their own G1 work. So the two surfaces disagreed by two on
    # a number both labelled the same way, and the larger one was attributed to the wrong person.
    #
    # `awaiting_approval` is the kernel's own answer to "what is the Chair's to sign", and
    # `holon status` reads it; taking the count from the same place means a reader who checks one
    # against the other finds them equal.
    approve = len(k.work.awaiting_approval(vocab.CHAIR))
    # The employee-assigned approvals are a DIFFERENT queue with a different owner, so they are
    # counted separately rather than folded in: 2 G1 approvals sit with employees and are theirs.
    _emp_approve = one("SELECT COUNT(*) FROM tasks WHERE stage = 'approve' "
                       "AND status IN ('ready', 'claimed')") - approve
    incidents = one("SELECT COUNT(*) FROM tasks WHERE task_class = 'incident' AND status = 'open'")
    inc_by_class = list(conn.execute(
        "SELECT COALESCE(task_class, '(none)'), COUNT(*) FROM tasks "
        "WHERE task_class = 'incident' AND status = 'open' GROUP BY 1 ORDER BY 2 DESC"))
    leases = one("SELECT COUNT(*) FROM runs WHERE status = 'running' AND lease_until > ?", now)
    outbox = one("SELECT COUNT(*) FROM messages WHERE ack_required = 1 AND acked_at IS NULL")
    open_by_stage = list(conn.execute(
        "SELECT COALESCE(stage, '(work)'), COUNT(*) FROM tasks "
        "WHERE status IN ('open', 'ready', 'claimed') GROUP BY 1 ORDER BY 2 DESC"))
    outcomes = list(conn.execute(
        "SELECT COALESCE(t.dept_id, '(none)'), r.status, COUNT(*) FROM runs r "
        "LEFT JOIN tasks t ON t.id = r.task_id GROUP BY 1, 2 ORDER BY 3 DESC"))
    depts = {d: n for d, n in conn.execute("SELECT id, name FROM departments")}

    def dept(d):
        return f"{depts.get(d, d)}"

    data = {
        "chokepoints": {
            "chair_approve": approve,
            "employee_approve": _emp_approve,
            "incidents_open": incidents,
            "claim_leases_live": leases,
            "notify_unacked": outbox,
            "broker_requests": None,  # not persisted: served and forgotten by design
        },
        "incidents_by_class": {k: v for k, v in inc_by_class},
        "open_work_by_stage": {k: v for k, v in open_by_stage},
        "outcomes_by_department": [
            {"department": dept(d), "status": st, "runs": n} for d, st, n in outcomes],
        "not_visible": [
            "broker_requests: the broker serves over a socket and persists nothing",
            "per-unit outcomes: no table links a run to a unit (runs reach tasks, tasks reach "
            "departments); the 32 declared units have 64 services and no invocation counter",
        ],
    }
    lines = ["queues (read-only)", "",
             f"  chair approve            {approve} waiting on the Chair"
             + (f" ({_emp_approve} more with employees, who sign their own)"
                if _emp_approve else ""),
             f"  incidents open           {incidents}"]
    for cls, n in inc_by_class[:6]:
        lines.append(f"      {n:>4}  {cls}")
    lines += [
        f"  claim leases live        {leases} running against a live lease",
        f"  notify unacked           {outbox} requiring an ack",
        "  broker requests          not persisted (served and forgotten)",
        "",
        "open work by stage       " + (", ".join(f"{s}={n}" for s, n in open_by_stage) or "-"),
        "outcomes by department   (runs; a department with failures and no successes is the "
        "starvation signal)",
    ]
    for d, st, n in outcomes[:12]:
        lines.append(f"      {n:>4}  {st:<10} {dept(d)}")
    _out(args, data, "\n".join(lines))


@command("doctor", "any", "check the instance's live state: integrity, invariants, audit chain, security, and the "

# SECTION D-LIFECYCLE

# FILE: holon/cli.py (lines 2354,2400)

@command("lifecycle list", "any",
         "every automation and its lifecycle state (proposed, testing, production, retired) and "
         "whether its quality dossier is proved -- a TESTING row with a proved dossier is one the "
         "Chair may flip")
def cmd_lifecycle_list(args, k):
    rows = _lifecycle(k).all()
    # PROVED IS THE COLUMN THAT DECIDES A FLIP, AND IT WAS INVISIBLE HERE. `state` alone reads
    # "testing" for all 125 automations, which is true and useless: the flip gate refuses a dossier
    # whose twice-run probe never ran, and until round 90 nothing produced one. With 35 automations
    # proved and 90 not, the surface the Chair would use to choose showed no difference at all --
    # the same shape as a gate whose producer nothing calls, one surface over.
    #
    # A TESTING row that is proved is exactly what "ready to flip" means, so the line says so. It
    # does not flip anything: the flip is `lifecycle set` and it stays the Chair's.
    def _line(r):
        proved = "proved" if r.get("probed") else "unproved"
        mark = "  <- PROVED, may be flipped" if (r.get("probed") and r["state"] == "testing") else ""
        return (f"{r['state']:<11} {r['kind']:<10} {r['ref']}  {proved:<9} (since {r['since'][:19]}"
                + (f", by {r['changed_by']}" if r.get("changed_by") else "") + ")" + mark)
    _out(args, rows, "\n".join(_line(r) for r in rows) or "no automations are declared")


@command("lifecycle show", "any", "one automation's lifecycle row, including its dossier and its note",
         arg("ref"), mutates=False)
def cmd_lifecycle_show(args, k):
    lc = _lifecycle(k)
    kind, row = _find_lifecycle(lc, args.ref)
    if row is None:
        raise SystemExit(f"no automation {args.ref!r}")
    _out(args, dict(row),
         f"{row['state']:<11} {row['kind']:<10} {row['ref']}\n"
         f"since {row['since']} by {row['changed_by'] or 'unknown'}"
         + (f"\ndossier: {row['dossier']}" if row["dossier"] else "\ndossier: none")
         + (f"\nnote: {row['note']}" if row["note"] else ""))


@command("lifecycle promote", "chair",
         "flip an automation from testing to production: grant it full autonomy (Chair only)",
         arg("ref"), arg("--kind", choices=list(vocab.AUTOMATION_KINDS)),
         arg("--dossier", help="path to the quality dossier this grant rests on (required by R5)"))
def cmd_lifecycle_promote(args, k):
    if not args.kind:
        kind, _ = _find_lifecycle(_lifecycle(k), args.ref)
        if kind is None:
            raise SystemExit(f"no automation {args.ref!r}; pass --kind to declare one")
        args.kind = kind
    try:

# SECTION E-GATES

# FILE: holon/execution/breaker.py (lines 364,372)

        # NO CHECK BOUND, NO AUTOMATIC RE-ARM. `check_id` is the gate's own statement of what has
        # to be repaired. A subject gated with none has made no such statement, and opening it on a
        # passed check that was never named would be a gate that opens on nothing -- the old
        # ladder's failure in new clothing. The Chair's `release()` remains the only path for those.
        if not check_passed:
            return False
        bound = (row["check_id"] or "").strip()
        if not bound:
            return False

# SECTION F-EVIDENCE

# FILE: docs/REGRESSION.md (lines 609,631)

| Round 76, 2026-11-23 (`holon_submit` reported `submitted: true` for a submission the kernel had REFUSED, and the body resubmitted until the harness killed it -- 31 runs in two hours) | Rounds 66/67/68/75 fixed four layers of 'correct work recorded as a failure'. A fresh cluster of 31 `result_landed` in two hours, on the newly-draining plan lane, showed the fifth and the actual source: `adapters/deepseek-harness/plugin/lib/tools.js`, `submitResult()`, wrote `result.json`, called `holon submit --file`, and returned **`{submitted: true}` unconditionally -- discarding the response.** But `holon submit` answers `{"breach": [...]}` when the kernel refused the envelope: `_contract_breach` marks the run `failed`, the stage is recycled, and the DECISION IS DISCARDED. So the body read its own refusal as an acceptance and spent its remaining budget resubmitting to clear an advisory note until the harness killed it with 'the run's result was already in'. The agent's own log states both halves: 'the first submission was accepted (submitted: true) but learnings had breaches. I should resubmit with corrected shape'. It was accepted. It was not accepted. Both were true because the tool said only the first. Now the plugin reads `out.breach`, returns `submitted:false, accepted:false` with the breach list, and says the one sentence that stops the loop: the run is closed and cannot be submitted twice -- hand the corrected result in as your FINAL MESSAGE. Fixed in BOTH copies: the repo's `plugin/lib/tools.js` and the live instance's `plugin/holon-native/lib/tools.js`, which had already drifted (Nov 16 vs Nov 6), so a guard reading only one would pass on a tree whose live half still lied | `test_the_plugin_checks_the_breach_before_reporting_success`, `test_the_refusal_tells_the_body_not_to_resubmit`, `test_both_plugin_copies_agree` (`tests/test_adapters.py`) |
| Round 77, 2026-11-23 (the testing->production flip accepted a dossier that measured the history but never PROVED the automation still works -- objective 2's second load-bearing part was one boolean away from checkable and nothing stored it) | Verifying objective 2's substance rather than its machinery: a generated dossier on the live estate does carry real measurements (5 outputs from the outputs table, 2 runs, tokens marked UNKNOWN rather than a fabricated zero) -- but its probe reads `{"ran": false, "reason": "no probe command was supplied"}`, because the heartbeat's sweep cannot probe: re-running an operation's own command automatically could have side effects (a digest that sends, a posting that publishes). So the sweep is right not to probe and the pointer is right to attach -- and together they let a Chair flip an automation to production on a dossier that never proved it still works. `set_state` checked that a dossier EXISTS, not that its twice-run regression probe RAN. Migration 0039 adds `probed INTEGER NOT NULL DEFAULT 0`; `set_dossier` and `set_state` take it; the CLI records it only when the probe actually ran TWICE (one run shows the command works, two show it works the same way twice); and the flip gate refuses without it, naming the one command that produces the proof. Two fixtures broke on the new column, and the breakage was instructive: both named their migrations by hand, so 0039 was invisible -- the round-50 rule again, a check that validates each item it knows cannot detect an item it does not. Both now DERIVE the list from the files, with a guard per suite. `test_the_backfill_is_idempotent` re-applies 0038 alone: SQLite has no `ADD COLUMN IF NOT EXISTS`, and folding a one-shot DDL re-run into a backfill assertion would fail for a reason unrelated to its subject. NOTE: this row was written, then lost when a peer's concurrent write to this file landed between the write and the commit; `test_the_round_sequence_has_no_gaps` caught the gap and the row was restored verbatim | `test_a_flip_needs_a_proved_dossier_case` (`tests/test_lifecycle.py`), `test_a_dossier_without_a_probe_does_not_carry_the_flip`, `test_a_proved_dossier_does_carry_the_flip`, `test_the_sweep_only_claims_a_probe_that_actually_ran` (renamed in round 90, when the sweep gained a real producer: the assertion moved from the literal `probed=False` to the derivation, so a hardcoded `probed=True` still fails it), `test_the_fixture_applies_every_lifecycle_migration` (`tests/test_lifecycle_behaviour.py`) |
| Round 78, 2026-11-23 (the broker had been running since 11-17, `repair` entered the contract on 11-18, so for 5.6 days every repair submission was refused -- a stale PROCESS, not a wrong file) | Chasing a rising `result_landed` count (31 -> 41 in two hours) after round 76's plugin fix. The fix WAS live -- the agent's transcript quotes the new refusal text verbatim ("I must hand in the corrected result as my FINAL MESSAGE instead of resubmitting") -- so the resubmission loop was fixed and something else was still failing the runs. The audit trail gave the real cause: `result contract breach: unknown stage 'repair'`, 8 times in two hours. But the repo's `contract.SPECS` contains `repair` and `contract.validate('repair', ...)` succeeds. The kernel is a fresh process every tick; the BROKER is not. `holon-broker.service` had been up since **2026-11-17 14:07**, and `repair` entered `contract.SPECS` in commit a680c97 on **2026-11-18 06:49** -- 16 hours later. So the long-lived process every agent submits THROUGH was serving a contract that predated the stage, refused every repair hand-in as `unknown stage 'repair'`, and `_contract_breach` marked each run `failed`. The same staleness hid round 68's annotation repair (2026-11-23 02:22) from the submit path. The doctor's broker check tested REACHABILITY, which passed the whole time. Fixed by restarting the broker (verified: all 8 stages including repair, annotation_repair true), and made detectable: the broker now answers a reserved argv `__holon_broker_version__` with the code it is running (its SPECS keys, its vocab stages, whether it has `_drop_malformed_annotations`, its pid), `isolation.broker_code_version` is the client, and the doctor reports `isolation.broker_stale` -- naming the restart command and saying plainly that the tree is correct and the PROCESS is old. A false lead worth recording: `build/lib/holon/core/contract.py` is a stale build artifact with no `repair` stage, and it shadowed the package when `build/lib` reached sys.path -- real, but not the live cause; `bin/holon` sets PYTHONPATH to the repo root and the broker's path was the stale-code route | `test_the_broker_answers_a_version_probe`, `test_the_probe_asks_for_the_annotation_repair_too`, `test_the_doctor_compares_the_broker_to_the_vocabulary` (`tests/test_integrity.py`) |
| Round 79, 2026-11-23 (every unit this repo ships restarted on failure with NO start limit, and the Notion mirror had restarted **10,340 times** over 3.6 days while reading `activating` -- a crash-loop is a failure, not a state to live in) | Investigating the doctor's `notion.mirror` error found the service crash-looping: a data source the Notion integration could not see returned 404 on every pass, and `Restart=on-failure` with no `StartLimitIntervalSec` restarted it every 30 seconds. 10,340 restarts, ~3.6 days, and the unit read `activating (auto-restart)` the whole time -- so systemd was doing exactly what it was told, nothing was `failed`, and no alert fired. A service burning a process every 30 seconds while reporting itself as coming up. The same check on the other units found `holon-broker.service` with `Restart=always` and no limit either -- the service that round 78 had just found serving stale code for 5.6 days, and whose failure mode is the same shape. All three templates now carry `StartLimitIntervalSec=300` / `StartLimitBurst=5` in [Unit] (not [Service], where systemd ignores them -- a guard asserts the section), and the live units were patched and reloaded. With a limit the loop ends in `failed`: visible to `systemctl --user list-units`, to the doctor, and to anyone reading the instance. Also restored this ledger's round 77 row, which a peer's concurrent write to this file had dropped between the write and the commit -- `test_the_round_sequence_has_no_gaps` caught the gap | `test_every_restarting_unit_has_a_start_limit`, `test_the_start_limit_is_in_the_unit_section`, `test_the_install_template_for_cloudflared_has_one_too` (`tests/test_install.py`) |
| Round 80, 2026-11-23 (the executive bylaws declare a `charter` slot holding `["steward"]`, the ONLY role that performs `repair` and `retro`, nobody fills it -- and every repair stage the organization routes to its head office was therefore unclaimable forever; `dept roles` had said INCOMPLETE for days with no reader) | Investigating `graph.unstaffed` (8+ repair stages with no active employee who can claim them). Traced the claim path: `org.staffing('executive')` answers `profile executive — INCOMPLETE`, and `holon dept roles executive` spells it out: `ok ceo head+planner Ava / ok strategy researcher Uma / ok audit verifier Vik / -- charter steward vacant (needs 1)`. `vocab.ROLE_STAGES` gives `head -> [approve, shape]` and `steward -> [repair, retro]`, so the Executive Office can never perform repair. Confirmed through the kernel's own `claimant()`: Ava `['approve','plan','shape']`, Uma `['research']`, Vik `['verify']` -- none can claim repair, while Tess in Tools can because her department has a steward. The 8 waiting stages were all `Recurring finding: Incident: ...` raised 11-18, including one for `doctor reports graph.unstaffed` -- the doctor's unstaffed error producing a repair stage that is itself unstaffable. The signal was complete and automated; the reader was missing (the round-73 pattern a fourth time: `reconcile_if_due`, `classify_failures`, `dossier.build`). `holon/integrity/doctor.py` gains `slots.vacant`: it reads `org.staffing(slug)` for every department, translates the vacant slots' roles into the stages they perform via `ROLE_STAGES`, compares against stages some READY work actually needs, and reports only then -- so a profile choice that costs nothing stays quiet. Three departments fire on the live estate: Executive Office (repair, retro), Pioneer and Operations (all seven stages each). This is a roster gap, not a routing bug, and no code path can move the work without it; hiring and reassignment are the Chair's | `test_the_doctor_reads_slot_coverage`, `test_a_vacant_slot_is_only_reported_when_work_needs_it` (`tests/test_integrity.py`) |
| Round 81, 2026-11-23 (NOT A DEFECT -- recorded so it is not re-investigated: the first two post-broker-restart breaches were a research agent omitting the REQUIRED `terrain[].source` on all 17 items, and the kernel's refusal plus stage-recycle is the design working) | After round 78's broker restart the breach class CHANGED: from `unknown stage 'repair'` (a stale process) to `missing 'terrain[0].source'; ... [1] ... [2] ... [3] ...` -- which is the contract validating for real for the first time. Verified all three sides agree and the kernel is right. (1) The contract: `contract.SPECS['research']['terrain']` is `F("list", required=True, items=F("object", fields={"content", "source": required, "kind", "confidence"}))`, documented "one item per fact a planner needs, each with its source". (2) The brief: `holon/skills/holon-researcher/briefs/research.md` rule 3 says "Every terrain item is one fact a planner needs, with its **source** (path:line, command and its output, URL)", and the worked example at line 28 shows `"source": "where you saw it"`. The two mechanisms AGREE, so this is not the round-59 shape. (3) The run: `result.json` holds 17 terrain items with keys `['confidence','content','kind']` and `source=None` on every one -- a systematic omission, not a truncation (the file parsed, and the brief warns separately about argument truncation). So the agent did not comply. The recovery path is intact: the stage row is back to `status='ready'` with `attempt=1, max_attempts=2`, so the kernel will re-dispatch it and the agent gets another attempt. Nothing to fix; recorded because a changed breach class looks exactly like a new defect and the honest answer here is that the guard is finally running | `test_research_and_retro` (`tests/test_core.py`) -- it asserts a terrain item without `source` is refused, which is exactly the rule the agent broke; no new guard, because this is a verified non-defect |
| Round 82, 2026-11-23 (the CEO's own job description told it "your initial authority is G4" while the authority table held G1 -- both written by the same `hire` call, because the NUMBER comes from the live autonomy policy and the PROSE was hand-written with no generator) | Following the 88-item Chair queue back to its cause. `resolve_approver` is correct (HOD -> CEO -> Chair, nobody approves their own plan), so the queue is the authority table: every employee holds G1 and only the chair holds G4. Then the CEO's own card: `holon emp show` / the `job_description` column says "Approve within authority: your initial authority is G4 (the CEO slot's `ceo_initial_max`). Approvals beyond it route to the Chair" -- while `org.authority_of(ceo, None)` returns **1**. Both come from the same `hire` call: `org.py:277` writes the number from `self.policy(EXECUTIVE)["ceo_initial_max"]`, which is **1** while the autonomy profile is `supervised`, and the prose was hand-written when Ava was hired on 2026-10-21. Behaviour was CORRECT throughout -- routing reads the table, not the prose -- so nothing failed; what was wrong was the organization's description of itself, in the one sentence an employee reads to decide what it may sign off. An employee that believes it holds G4 attempts a G4 approval, is refused, and reads the refusal as a defect. Fixed the live card to name G1 and the profile that produces it, and added `card.authority` to the doctor: if a job description matches `authority is G(\d)` that grade must equal `org.authority_of(...)`, proven both directions on a copy (silent on a match, fires on a reintroduced mismatch). Note the copy-based rehearsal initially read STALE data because the live write was still in the WAL -- `cp work.db` alone does not carry it, so `PRAGMA wal_checkpoint(TRUNCATE)` first. Separately recorded as a Chair decision: widening an employee's authority is the Chair's, and the queue stays until they either grant department heads a G2 ceiling or accept that interventions scale with throughput | `test_the_doctor_compares_the_card_to_the_table`, `test_the_check_is_silent_when_the_card_matches` (`tests/test_integrity.py`) |
| Round 83, 2026-11-23 (the classifier read the AGENT'S OWN PROSE as the cause of death: 18 of 124 runs whose log says `result was already in` were classed `permission` instead, because the agent quoted "permission denied" while reasoning about a refusal it had ALREADY worked around) | Reading the 5 post-restart failures individually rather than by class count. One plan run was classed `permission` with the evidence field reading: *"stat this run: /home/ishanp/holon/holon.toml is -rw-r-xr-- ishanp:ishanp 75258 bytes -- 'other' has read, so the recorded 'Permission denied at 75258 bytes' is a seat/ACL denial, not a mode denial"*. Checked the file: `-rw-r-xr--` with `other::r--`, plus an explicit ACL DENY for the agent user (`user:holon-agent-...:---`). **The agent was right and the classifier was wrong.** Read all 19 occurrences of "permission denied" in that log: every one is the agent's own prose -- quoting a memory record, or reasoning about whether the refusal was real. The agent re-ran the probe as separate calls, recorded the refusal in `refusals`, and submitted; the log ends `[stopped: the run's result was already in]`. The `permission` pattern (line 39) is checked BEFORE `result_landed`, and the docstring says "first match wins, so the order is the order of specificity" -- but `result_landed` is the MOST specific statement a log can make: the DRIVER saying the result was already in. Measured the whole population: 124 failed runs carry the landed marker, **18** are classed something else, and all 18 are `permission` (33 of 50 permission-classed runs stay `permission` -- the genuine ones, verified unchanged). Moved the `result_landed` rule to the front of `_PATTERNS`, so a class the driver states about the run's fate outranks a phrase the body wrote. Cost of the defect: nothing reads `result_landed` for behaviour (`grep` finds it only in vocab.py), so the harm was diagnostic -- a permission fault reported that never happened, sending the operator to the trust boundary instead of the driver, and any future consumer of the class inheriting 18 wrong rows | `test_a_landed_result_outranks_a_phrase_the_body_quoted`, `test_a_genuine_permission_fault_is_still_permission`, `test_the_marker_is_checked_before_the_permission_signature` (`tests/test_failure.py`) |
| Round 84, 2026-11-23 (round 78's stale-broker detector compared STAGES, so it missed a broker that predated a change to the FAILURE CLASSIFIER -- and `_close_run` runs in the broker, so a rule-order fix waits on a restart exactly as a new stage does) | Verifying round 83's classifier fix on the live estate found a `permission`-classed run at 00:45 UTC whose log says the result landed -- the fix was committed at 01:01, so the broker was still running the old `failure.py`. Round 78's `isolation.broker_stale` said nothing, because it compares `SPECS` keys and the stages had not changed. The detector was narrower than the problem it was built for: the broker holds far more than the contract. Generalized it: the broker now reports a `code_fingerprint()` -- every `.py` under the package root contributing path, size and mtime to a digest -- and the doctor compares the broker's digest to this tree's, naming the restart when they differ. First implementation was WRONG and the test that would have caught it was the one I wrote: `code_fingerprint()` statted the files at REQUEST time, so the broker answered with the current disk state and the doctor compared two readings of the same disk -- appending a line to `failure.py` and re-running the doctor reported 'broker_stale: 0 findings' on exactly the defect it exists to detect. A detector that cannot fire is worse than none, because it answers the question. Fixed by taking the snapshot once at import (`_CODE_AT_IMPORT`), so the answer describes the code the process LOADED; proven both directions -- silent when the digests match, fires when the tree moves after start, quiet again after a restart | `test_the_fingerprint_is_frozen_at_import`, `test_the_broker_reports_its_code_with_the_stages`, `test_the_doctor_compares_the_digest` (`tests/test_integrity.py`) |
| Round 85, 2026-11-23 (SECURITY: the Chair key dir was 0770 with a DEFAULT ACL granting the agent user rwx, so all 455 keys -- the live Chair key included -- were 0670 with a named entry for the agent; an agent that can read the Chair key can act as the Chair. `holon/integrity/keys.py` has documented "the key dir is 0700 and each file 0600" since it was written and NOTHING enforced it) | `security.chair_key` fired on the live key. Investigated instead of re-chmod'ing: `stat` gave 670 and `getfacl` gave `user:holon-agent-...:rwx` on the FILE and `default:user:holon-agent-...:rwx` on the DIR. So the mode was only half the problem -- the DEFAULT ACL re-grants rwx to the agent on every key minted afterwards, which is why an earlier `chmod 600` sweep had not held. Measured: 126 files at 600 and **329 at 670**, the live Chair key among them, plus `keys.quarantine/`. The kernel's own writer is correct (`init_chair_key` uses `0o600` and `chmod 0o700` on the parent), so the grant came from outside: the instance's key dir lives under `~/.config/holon/`, not `$HOLON_HOME`, and the isolation plan's ACL sweep reaches it. Severity checked rather than assumed: the parent `~/.config/holon/` has `other::---` and no agent entry, so the agent cannot traverse in TODAY -- the exposure is latent, reaching the key the moment anything grants traversal, and it is the one principal that must never hold the Chair's credential. REMEDIATED: `setfacl -b -k` on the dir (removes extended AND default ACLs), `-b` on every key recursively, then 0700/0600 -- 455 of 455 now 600, dir 700, quarantine 700/600, doctor 0 findings. And made enforceable: `holon keys secure` (`--apply`, dry run by default, `mutates=False` so the dry run works read-only) strips the ACLs and sets both modes over the whole tree; the doctor rule now covers the dir's mode, a DEFAULT ACL naming another user, and every key readable by group or other -- because the mode alone cannot see the half that re-grants it. Proven against a deliberately broken copy: all four findings fire, including the default-ACL one; the live estate reports 0 | `test_the_module_documents_the_invariant_and_now_enforces_it`, `test_the_sweep_counts_every_key_recursively`, `test_the_doctor_checks_the_mode_and_the_default_acl` (`tests/test_integrity.py`) |
| Round 86, 2026-11-23 (the grading floors every script-lane and novel-class plan at G2, and every active employee holds G1 -- so 159 ready approvals sit one grade above everyone who could sign them and route to the Chair, which announces itself only as a queue that never drains) | Investigating the 10 `schedule.skipping` errors found 11 recon schedules sharing one shape: `[research done, plan done, approve READY]`, no live run, not abandonable. The approve stage routes to the Chair and nothing claims Chair-assigned work autonomously, so the schedule skips forever. That is not a defect in the rule -- `_recurring_instance_abandoned` correctly requires no live run and no ready stage, and a ready approve is exactly what it must protect -- but the rule's MESSAGE asserts a cause that is false for this population: *"the previous instance is still open (schedule.nowake), so the operation is waiting on work it never finishes"*. It is waiting on work only the Chair can finish. Chasing why: the whole queue is `approver='chair'`, 158 ready against **235 approvals employees have completed** -- so employees do sign, they just cannot sign these. Grade reasons from a live sample: `"a script work runs unattended, with no body to check it: floor G2"` and `"task class 'improvement' has fewer than 3 verified successes (novel work): floor G2"`, and `org.authority_of` says the highest any active employee holds is **G1** (Tess). Both mechanisms are correct alone; the disagreement between them is the defect, and it surfaces only as queue growth. `approvals.unreachable` now names it: compare the authority table to the grades of ready Chair-routed approvals, report the grades that exceed every employee's ceiling with counts, and say plainly that widening authority or lowering a floor is the Chair's. Proven both directions on a copy: fires at 159 (G2: 107, G3: 52), silent after granting one employee G3. Note for the next reader: the message itself was also wrong for 9 of the 10 rows it fired on, so it is fixed too: `schedule.skipping` now reads the BLOCKING STAGE instead of asserting one -- an approve is reported as routed to the Chair, a schedule with no open instance as NOT `schedule.nowake` at all (company-kb-regrade had none and the message still said its previous instance was open), and only a genuinely-open non-approve instance gets the original wording. Two bugs on the way, both mine and both caught by running it: `_prev` is already the id so `_prev[0]` took its first character and matched nothing, and `q()` takes varargs not a tuple. A rule that names the wrong cause sends the operator to `schedule.nowake` for a condition that has nothing to do with it -- the round-59 shape (two mechanisms, one name), the same failure as round 83 | `test_the_doctor_reads_the_table_against_the_grading`, `test_the_finding_is_quiet_when_a_grade_is_reachable`, `test_the_rule_reads_the_blocking_stage`, `test_the_rule_does_not_claim_nowake_without_an_instance` (`tests/test_integrity.py`) |
| Round 87, 2026-11-23 (a schedule's breaker gate could be OPENED but never CLEARED: the reaper recorded the crash under `schedule:<sid>` while every success cleared `work:<task>` keys, so 5 schedules sat `gated` forever after dispatching runs that SUCCEEDED -- the reader/writer shape, one stage over) | Chasing what the 5 new `gated` rows mean (they appeared at 02:05 while the breaker was recorded as `gated 5, retrying 21`). The named runs SUCCEEDED at 01:45 and 02:01 on the very schedules the gate closed. Two defects, both required to be fixed together. (1) The dispatch reaper records a crash under `schedule:<sid>` -- correctly, a wake that dispatches into a crash is that SCHEDULE's failure -- but `subject_keys_for` built only `template:` and `work:` keys, because a task does not know which schedule woke it. Verified on a copy: for a run of `sch_01M77A3PCVJA7ZYKZ971JEWBNX`, the keys the reader matches were six `work:tsk_…` pairs and the `schedule:` key was **absent**. So the gate's only exit was the Chair's `release()`, which makes a false positive permanent. (2) `record_dispatch`'s crash arm hardcoded stage `execute`, while those wakes are `research` and `verify` -- so even once the key existed, a success cleared its OWN stage and never met the gate. Fixed both: `subject_keys_for` links the run to its dispatch's schedule (guarding on the table's presence -- the unconditional join broke 20 breaker fixtures with `no such table: dispatches`), and the reaper records at the SCHEDULE's own stage, plumbed through a new `_stage_override` on `record_run_outcome` (whose `_subject_override` arm passes a schedule id, not a task). Proven on a copy in the two-step order the failures actually happen: `record_failure(schedule:…, 'research', operational, retry_after=1)` -> `retrying`, then a SUCCEEDED run -> **gate CLEARED**. Cause of the original crashes: 10 dispatches spawned 11-21 15:46 and never finished, reaped 11-23 02:05 -- 2 days. Reaping them is correct; what was not correct is that a stale crash could close a schedule that was demonstrably healthy | `test_the_schedule_key_is_reachable_from_the_run`, `test_the_failure_is_recorded_at_the_schedules_own_stage`, `test_the_stage_override_reaches_the_outcome`, `test_a_transient_failure_still_gets_its_full_budget` (in tests/test_breaker.py) |
| Round 88, 2026-11-23 (`holon migrate` -- the one command that resolves `SchemaBehind` -- refused to run on exactly that state, naming itself in its own refusal, and no test in the suite ran the command) | `Kernel.__init__` calls `db.init_or_check`, which raises `SchemaBehind` on any writable open of a database with a pending migration -- and `cmd_migrate` is handed an ALREADY-CONSTRUCTED Kernel. So with one pending migration, every command on the instance was dead (`holon status`, `tick`, `lint`, `doctor`) until someone edited the database by hand, and the one message that fired said *"Run `holon migrate`"* -- naming a command that could not execute. The suite proved the refusal (`test_an_established_database_that_is_behind_refuses` and its companions) and never ran the recovery: the round-73 shape (a documented mechanism with no reachable caller) applied to the escape hatch itself. Fixed with `allow_behind` on the Kernel, passed by the CLI ONLY when `cmd.path == ('migrate',)` -- derived from the command path, so no other verb can reach it, and defaulting to False so the 2026-11-18 outage (opening the database *was* the request to migrate) is not re-opened. Four guards: the gate still refuses for every other path, the flag opens a behind database, it is not default-on, and only that verb passes it (`tests/test_explicit_migrations.py`). **My own error this round, recorded:** a rehearsal intended for a scratch copy hit the LIVE instance -- `timeout 300 python3 -m holon --home .mg migrate --yes` -- because I read the snapshot path `~/holon/backups/holon-backup-20261123T030454` in the output and re-ran the same command against a remade `.mg` while `HOLON_HOME` was unset; the second run resolved differently and migration 0040 was applied to `~/holon/execution/runtime/work.db` at 03:05:04. It was the intended migration on the intended instance, a snapshot had been taken first per the command's own contract, and the live doctor + tick both ran clean afterwards (0 stage mismatches, gates 6/22) -- but it was not what I meant to do and the rehearsal discipline needs the fix recorded: a destructive command rehearsed by hand must be proven against the copy's OWN path first, never re-typed after seeing a live path in the output | `test_a_writable_open_still_refuses`, `test_the_kernel_flag_opens_a_behind_database`, `test_the_flag_is_not_default`, `test_only_the_migrate_verb_passes_it` (`tests/test_explicit_migrations.py`) |
| Round 89, 2026-11-23 (the last silent failure was already fixed and the streak was stale -- verification round: `company-kb-regrade` sat at streak 4 on a `HOME: unbound variable` that commit 04378aa had already fixed, and the estate had produced ZERO `command_error` runs since) | With silent failures at 1, traced the last one rather than re-fixing it. `sch_01M6NG948Z1E13GVHAQPVKX78P` (Routine: company-kb-regrade, `40 7 * * *`) had `failure_streak=4` -- AT the breaker's agent threshold, so the window counts it as STUCK and nobody has noticed. The runs: `command_error`, twice, both with `failure_evidence` EMPTY, because a script-lane failure's evidence is the log and `_close_run`'s classifier reads the log's tail rather than filling the column for a `[exit] N` line. The log says the cause plainly: `company-kb-regrade.sh: line 12: HOME: unbound variable`. The script begins `set -uo pipefail` and then `cd "$HOME/holon/..."`, and the script lane handed it an allowlist with no `HOME` -- so the script was right to fail loudly and the ENVIRONMENT was wrong. Commit 04378aa (round 76's neighbour, "the last silent failure was a script that could not find its own home") had already added `HOME` to `briefs.kernel_env`, with two guards in `tests/test_script_lane.py` (the allowlist carries HOME; the allowlist still carries no credential), and `Kernel._check_env` -- the path the script lane runs through -- is `kernel_env` plus `HOLON_HOME`, so the fix is LIVE for this exact schedule. Verified rather than assumed: 0 `command_error` runs since 23:00, and the schedule's own `last_run_at` (07:40 on 11-22) PREDATES the fix, so the streak is stale state and not an open defect. `schedule enable` recomputes `next_run_at` but this schedule already points at its next real occurrence, so it will clear on its own at 07:40 today; no reset command exists and none was warranted. Recorded because "1 silent failure" reads as an open defect and is, this once, a clock that has not reached the fix yet | `test_the_allowlist_carries_home`, `test_the_allowlist_still_carries_no_credential` (`tests/test_script_lane.py`) |
| Round 90, 2026-11-23 (the twice-run probe had no producer that anything called, so 125 automations sat at `probed=0` / 0 in production forever -- the gate was right and the estate was stuck, and the evidence it demanded was already in `runs` every time an automation fired) | Re-reading objective 2 against the live table rather than trusting the earlier green: `lifecycle states {'testing': 125}`, dossiers attached **125/125**, `probed=1` **0**, `production` **0**. So objective 2's second clause was UNMET and objective 1's Chair-only flip was UNREACHABLE -- not because the gate was wrong but because nothing could pass it. `regression_probe` needs a COMMAND, run twice; the heartbeat's sweep has none, because re-running an operation's own command could have side effects (a digest that sends, a posting that publishes) -- so the sweep was right to attach `{"ran": false, "reason": "no probe command was supplied"}`, and `holon lifecycle dossier --probe` was the ONLY producer of `probed=1`, which nothing calls automatically. Measured: 12 automations had >=2 successful runs by the dispatch link, and once the fallback existed **35 of 125** proved from their own history -- including `company-kb-regrade`, whose two successes predate the HOME fix. Added `dossier.probe_from_own_runs`: when no command is supplied it reads the automation's own `succeeded` runs and reports `{"ran": true, "source": "own_runs", "times": N, "runs": [ids], "verdict": "succeeded twice", "limits": ...}` -- and the `limits` field is load-bearing: an automation's own two firings had different inputs and no output equality was checked, so this proves it still WORKS (what the gate asks) and not that it is DETERMINISTIC (what a commanded probe compares). A reader who took `probed=1` for 'deterministic' would be over-reading it, so the limit travels with the evidence. `_sweep_dossiers(refresh_probed=True)` now revisits attached-but-unproved rows, and the heartbeat passes it -- a flag written once and never revisited is a fact that decays in place (the round-72 shape). Both the CLI and the sweep read the PROBE'S OWN VERDICT instead of recomputing it, so two copies of 'what counts as proof' cannot drift. Proven on a copy in both directions: a PROVED automation flips to production, an UNPROVED one is still refused with `LifecycleError` -- the gate was not weakened, it was given a producer. One guard had to change shape honestly: the old sweep guard asserted the literal `probed=False` in the sweep's source, which was right when nothing could prove; it is now `test_the_sweep_only_claims_a_probe_that_actually_ran`, asserting the DERIVATION (`probed=_probed`) and forbidding a hardcoded `probed=True` -- and note the trap: the first version of that assertion used the substring `probed=True`, which matches inside `refresh_probed=True`, so the guard fired on its own keyword | `test_the_fallback_reads_the_automations_own_runs`, `test_the_limits_travel_with_the_evidence`, `test_the_sweep_can_revisit_an_unproved_row`, `test_the_flip_still_refuses_an_unproved_dossier` (`tests/test_dossier.py`); `test_the_sweep_only_claims_a_probe_that_actually_ran` (`tests/test_lifecycle_behaviour.py`) |
| Round 91, 2026-11-23 (NO CODE CHANGE -- a verified causal chain, recorded: the verify stage fails 26 of 45 times, and verification is what lifts the task-class novelty floor, so a verify that cannot do its job keeps every plan in that class at G2 and every G2 plan routes to the Chair) | Chasing the last term of the success condition (`awaiting Chair 206`) one layer below the authority table, where rounds 79/82/86 stopped. Measured the queue: 144 ready approvals at G2 and 62 at G3 against the Chair, only 2 at G1 (which employees do hold and do sign). So the queue is entirely grades no employee can reach -- but WHY is the work G2? The grade reasons name two floors, and one of them is escapable: `task class 'X' has fewer than 3 verified successes (novel work): floor G2`. `grading.verified_in_class` counts distinct works with an `execute` output at `verified=1`, so a class graduates to G1 after three verified successes. Measured: of 226 execute outputs only **9** are verified (4%), and only **1** sits in a classed task -- so the novelty floor almost never lifts. Followed it to the verify stage itself: **26 failed, 18 succeeded, 1 timeout (58% failure)**, and the agents' own logs named the cause. (a) `spawnSync /home/ishanp/.local/bin/holon EACCES` -- the agent user could not execute the CLI, so `holon_tasks`/`holon_status`/`holon_run`/`holon_recall` all failed. VERIFIED ALREADY FIXED: the binary is 755 with an ACL of `user:<agent>:r-x`, and mentions cease entirely after 11-21 (11-16: 8, 11-17: 1, 11-20: 9, 11-21: 1, since 11-22: **0**). (b) The venture workdir `/home/ishanp/organism/organism/ventures/architectural-leads` is unreadable: `/home/ishanp/organism` is `drwx--x---` with `user:<agent>:--x`, so a body can traverse but not LIST, and every 'does the claimed artifact exist?' check is unanswerable -- the agent's own words: 'my policy grants the root but the OS denies it, that's a real reach gap'. The directory does not exist at all, and `workdir.missing` ALREADY warns for it (1 finding, naming the verify stage), so this is covered -- and I removed a new check I had written for it rather than add a duplicate that finds nothing. RECOMMENDATION, NOT DONE: `workdir.missing` is a WARNING, and `_doctor` opens an incident only for errors, so a work whose verify stage can never run reaches nobody; the existing comment justifies the warning (the run falls back to the run directory and still works), and upgrading it is a severity change that would open incidents, so it is the Chair's call | no new guard -- the existing `workdir.missing` warning covers the condition; the CLI-EACCES half is already guarded by `test_the_allowlist_carries_home` and the isolation ACL grants (`tests/test_script_lane.py`) |
| Round 92, 2026-11-23 (the lifecycle surface showed `state` and not `probed`, so 35 proved automations were indistinguishable from 90 unproved ones on the one surface the Chair would use -- and 53 of 79 wake schedules had no lifecycle row at all, against objective 4) | Two findings from one command. (1) `holon lifecycle list` printed `state kind ref (since, by)` and nothing else; all 125 rows read `testing`, which is true and useless once round 90 gave the sweep a probe producer: 35 automations are proved and may be flipped, 90 are not, and the surface showed no difference. The same shape as a gate whose producer nothing calls, one surface over. Fixed: each line now carries `proved`/`unproved`, and a `testing` row that is proved is marked `<- PROVED, may be flipped`. The command does not flip anything -- it has no `set_state` call, guarded -- the flip stays `lifecycle set` and the Chair's. `--json` already carried `probed` (35 rows). (2) The doctor's `lifecycle.coverage` reported undeclared/orphaned/proposed but not readiness, so the count reached nobody unless a command was run: it now appends `N of M testing automation(s) have a PROVED dossier and may be flipped to production`. A count, not a list, and not a finding -- a proved automation waiting for a decision is the lifecycle working, so it rides the coverage WARNING rather than opening an incident. (3) That new line exposed the real gap: **53 wake automations with no lifecycle row.** 79 wake schedules exist, 26 were declared, so objective 4's "the lifecycle applied to all operations, wake schedules and adopted units" was unmet for two thirds of them. Measured before acting: all 53 are ENABLED and all 53 have fired before, so adopting them to `testing` changes no firing behaviour (`proposed` would have stopped them; `testing` fires). Rehearsed on a copy -- 125 -> 178 rows, all `testing`, enabled wakes unchanged at 76 -- then applied live: `lifecycle adopt --apply --then-testing` -> `declared 53 of 53 (53 at testing), pruned 0 orphan(s)`, live 178 rows, kinds `{adopted: 37, operation: 62, wake: 79}`, enabled wakes still 76. One guard had to be re-scoped: asserting the readiness text against `doctor.run`'s source failed while the feature worked, because the coverage line lives in its own helper -- a guard that inspects the wrong scope reports a defect that is not there | `test_the_list_marks_a_proved_testing_row`, `test_the_list_does_not_flip_anything`, `test_the_doctor_reports_readiness_where_the_chair_looks` (`tests/test_lifecycle.py`) |
| Round 93, 2026-11-23 (a schedule-keyed breaker gate stopped the schedule from FIRING but left the work it had already created CLAIMABLE: `gated_task_ids` matched only `template:`/`work:` keys, so the class-blind ladder was the only thing stopping 2 tasks with 11 and 7 failures -- 1,682 refusals, every one telling an operator to wait for a stop the breaker had already made) | Auditing objective 5 through the refusal reasons rather than the counts: 2,914 refusals in the window, and 72% of them said `the work it could claim is backing off after repeated failures`. Objective 3 says the class-aware breaker REPLACES the class-blind ladder, so a ladder message dominating is a smell. Measured the two mechanisms against each other: `backed_off()` unions a flat `min(10min * 2^(n-n0), 1 day)` wait with `breaker.gated_task_ids()`, and only **2** tasks were counted by the ladder -- with 11 and 7 consecutive failures -- while the breaker gated 7 subjects and matched NEITHER of them. Traced why. Both tasks ARE gated: `schedule:sch_01M77A3PGZBC7DBACW28PV` was `gated` at stage `verify`, the very stage of the ready `verify` task; `schedule:sch_01M77A3P4HDPTTZXB0H6P4` was `retrying` at `approve`. But `gated_task_ids` resolved each task through `template:` (from `w.requested_by`) and `work:` (from `w.id`) and never through `schedule:` -- the key the dispatch reaper writes (round 87). So `schedule_gated()` read the gate and the schedule stopped firing, while the work it had already created stayed claimable. The round-33/40 reader-vs-writer family once more, and the direct cause of the ladder appearing to be the operative mechanism: it was catching what the breaker should have. Fixed by adding a third arm to `gated_task_ids` that resolves the schedules which ran the work (via `dispatches.schedule_id` joined to `runs`) and matches `schedule:<sid>`. Proven on a copy: the verify task is now excluded (136 tasks excluded vs 7 before, all 40 spot-checked trace correctly to a gated subject), the `retrying` task is correctly still NOT excluded, and a gate on a schedule that never ran the work does not reach it. The arm is guarded on the presence of `dispatches`/`runs`/`automation_gates` so the minimal fixtures that build only `tasks` still get the original answer -- the same lesson as round 87. Cost measured: 267 ms, called from `backed_off()` once per dispatch rather than per task, so the claim path does not pay for it. NOTE: strict lint is NOT fully green this round -- 2 `surface.vocab` errors in `adapters/telegram/{holon_telegram,render}.py`, both pre-existing and both in a peer's in-progress adapter work; my files are clean | `test_a_schedule_keyed_gate_excludes_the_work_it_created`, `test_a_retrying_gate_does_not_exclude`, `test_another_schedules_gate_does_not_exclude_this_work`, `test_the_template_arm_still_works_without_dispatch_tables` (`tests/test_breaker.py`) |
| Round 94, 2026-11-23 (163 open incidents on the Chair's board, and 91 of the 93 `Incident: runs keep failing on <task>` rows named a task that had since reached `failed` -- the work was over, no run was left to fail, and nothing ever closed the incident) | Counting the board rather than the queue: 163 open incidents (1,403 done, 57 cancelled), the oldest from 2026-10-30. Categorised them: 12 `doctor reports` (which `_resolve_incidents` CAN close), 24 `schedule keeps failing`, 1 `backup`, and **126 others**. The 126 are almost all `Incident: runs keep failing on tsk_<id>`, one row per stuck task -- and of the 93 that pattern, **91 name a task now at `failed`** and 2 name one still open. So the incident outlived its cause by design omission: `_resolve_incidents`' own docstring argues the case exactly ("an incident someone has already made obsolete stays open, so nobody reads it, and the next real one arrives beside a pile of closed-but-open ones"), but its query matches only `title LIKE 'Incident: doctor reports %'`. The incident generator keys a row per stuck task, so one bad afternoon leaves a hundred permanent entries. The 2026-10-31 `the scheduled backup failed` incident is the same shape one mechanism over -- the backups are healthy (3 complete, failures=0, newest 2026-11-23T03:04) and have been for weeks. Added `_resolve_run_failure_incidents`, called from the same sweep: it closes an incident when the task it names is in `vocab.TERMINAL` OR the task row is gone (collected or deleted -- either way nothing is left to fail), through `Work._finish` with `actor=\"kernel\"` so the close is hash-chained and is never recorded as the Chair's own act (the 2026-11-04 defect), and records a WAIVER rather than a guard -- deliberate: a doctor incident is re-checked by the check that just went clean, but a run-failure incident is re-checked by the task itself, and a guard on a terminal work would fire forever. Proven on a copy: **91 closed, 163 -> 72 open**, the 2 incidents whose tasks are still open correctly SURVIVE, and the audit trail shows `task kernel open -> done the work tsk_... is failed; no run is left to fail` plus the `incident:<id>:waived` setting. Also restarted the broker: it had been up since 03:12 UTC, before the round-93 commit, so it was serving a pre-fix `gated_task_ids` on the agent claim path -- `isolation.broker_stale` named it and now reports 0 findings | `test_a_done_work_closes_its_run_failure_incident`, `test_a_cancelled_work_closes_its_run_failure_incident`, `test_a_failed_work_keeps_its_incident`, `test_a_live_work_keeps_its_incident`, `test_the_close_is_hash_chained_and_names_its_reason` (`tests/test_aos_resilience.py`) |
| Round 95, 2026-11-23 (MY OWN ROUND-94 FIX WAS WRONG: it closed 91 incidents whose work had ended `failed`, the generator re-opened 84 of them 27 minutes later, and the board got WORSE -- correcting a fix is a finding too) | Verifying round 94 on the live estate instead of trusting the close count. The board read **163 open at 04:15, then 155 at 04:42** -- so 84 incidents had been created since 04:00, all in one burst at 04:42:07, all `Incident: runs keep failing on <task>`. Traced the generator (`_incidents`, the `w.status='failed'` arm): its query opens an incident for a work that ended `failed` with **two or more** failed runs, and the comment says why on purpose -- "a command that fails every night ended its work `failed` and told nobody". My sweep read `status in vocab.TERMINAL`, which INCLUDES `failed`. So it closed 91 at 04:15 and the generator re-opened 84 at 04:42, because the work was still `failed` and still met its own condition. Closing an incident whose cause the generator keeps re-finding is not a repair, it is a loop, and the board got worse rather than better. Corrected: the sweep now closes only when the work ended `done`, ended `cancelled`, or is gone -- a condition that no longer exists. A work that ended `failed` is a RECORD someone must read, and it stays. Proven on a copy: the sweep closes **0** of the 125 live incidents (all are terminal-`failed` or live), and the generator still opens its 30 genuinely-stuck jobs on the next pass, so the two no longer fight. The lesson is the one the ledger keeps relearning from a new direction: **a sweep that closes what a generator opens must read the generator's own condition first**, or it will re-close forever and report success each time -- a count that goes up on a repair is the tell | `test_a_failed_work_keeps_its_incident`, `test_a_done_work_closes_its_run_failure_incident`, `test_a_cancelled_work_closes_its_run_failure_incident` (`tests/test_aos_resilience.py`) |
| Round 96, 2026-11-23 (auditing all five objective clauses against the live estate: 4 of 5 hold, and the audit surfaced two real gaps -- 53 newly-adopted wakes with NO dossier at all, and a BYLAWS row that still described the pre-round-90 sweep) | Ran a clause-by-clause audit rather than trusting the earlier greens. (1) Lifecycle: **178 rows, all `testing`** -- 62 operation, 79 wake, 37 adopted -- so objective 4's "applied to all operations, wake schedules and adopted units" holds after round 92's adoption of the 53 undeclared wakes. (2) Dossiers: **125 attached of 178**, **35 proved**, 0 in production. The gap is real: the 53 newly-adopted wakes had none. Traced it -- `subject_key_for` DOES resolve a wake (to `schedule:<id>`), so the sweep was not silently skipping them; they were simply waiting behind the `dossier_per_tick` cap of 2. Verified by running the sweep once with a higher limit: 143 visited, and **dossiers attached went 125 -> 178**. A bounded per-tick sweep covering a 53-row backlog at 2/tick is ~27 ticks, which is by design (the BYLAWS row says "bounded per tick so a whole estate is covered over minutes rather than in one long stall"), so this is time rather than a defect -- but it was worth measuring instead of assuming. (3) Budget/breaker: `budget.unlimited=True`, `healing.breaker_enabled=True`, 8 gated + 17 retrying, and **0 ceiling refusals in 6h** -- objective 3 holds and the ceilings are genuinely inoperative rather than merely declared. (5) Refusals: **0 unexplained of 3,064** -- objective 5 holds on the dispatch path. AND THE AUDIT FOUND TWO THINGS: (a) the BYLAWS row for `dossier_per_tick` still said "only dossier-less rows are touched -- an existing dossier is the Chair's to refresh", which round 90 made false by adding `refresh_probed`; a config doc that contradicts the code is the `bind.config` failure class in prose form. Corrected to describe both arms and to say why the second exists (0 of 125 proved, so nothing could ever be flipped). (b) The doctor's `lifecycle.coverage` message appended its advice UNCONDITIONALLY to every clause, so on a fully-declared estate the readiness line ended with "declare them (`holon lifecycle adopt` reports, then --apply --then-testing writes) before enabling the flags" -- a remedy for a problem that no longer existed, attached to a sentence about how many dossiers are proved. Measured: 0 undeclared, advice still printed. Now the advice rides only the `any(undeclared.values())` clause. Two guards assert both halves, including that the readiness clause itself never carries the undeclared remedy | `test_the_declare_advice_is_conditional_on_something_being_undeclared`, `test_the_readiness_clause_never_tells_the_chair_to_declare` (`tests/test_lifecycle.py`) |
| Round 97, 2026-11-23 (`holon digest` -- whose own help calls it "what needs the Chair now" -- said **"nothing needs you"** while `holon status` said **"awaiting YOUR approval: 246"**; the digest is a NOTIFICATION CURSOR, so it goes quiet once the Chair has seen a row, while the work it announced is still pending) | Auditing the Chair's decision surface rather than the kernel's, because the success condition is measured in human interventions and the queue is what the Chair reads. `holon digest` printed `nothing needs you`; `holon status` printed `awaiting YOUR approval: 246   awaiting CEO/HOD approval: 2`; `holon digest --json` returned `[]`. With `--all` it returns **506 rows -- 250 incident, 246 decision, 9 question, 1 notice** -- so the 246 decisions ARE in the digest, and the default view is empty only because the `notify_seq` cursor has advanced past them. That cursor is load-bearing: the channel adapters render a BUTTON per row and rely on "new since you last looked", and `cmd_digest`'s own comment records the round that introduced it (32 of 36 rows were incidents classified as questions, so every incident got a reply affordance). So the cursor is right and must not change. What was wrong is the SENTENCE: "nothing needs you" reads as "no decisions are waiting", which is the opposite of the truth, on the one surface whose help says "what needs the Chair now". The same shape as every wrong-cause defect in this ledger -- a message whose literal meaning is narrower than what it says. Fixed in the empty branch only: it now reads "nothing NEW needs you" plus, when the queue is non-empty, "(N decision(s) are still waiting -- `holon digest --all` shows what you have not seen; `holon status` counts the queue)", with N taken from `k.work.awaiting_approval(vocab.CHAIR)` -- the SAME derivation `holon status` uses, so the two surfaces cannot disagree about the number. `--json` still returns `[]` and the cursor read is untouched, guarded, because turning the digest into a queue dump would break the adapters' buttons. Also verified clause 2 end to end this round: of 178 automations, **35 qualify** for a probe on their own successful runs and **all 35 are proved** -- so `probed=35` is complete rather than stalled, and the remaining 143 need either more successes or a commanded probe | `test_the_empty_view_names_the_queue_it_is_not_showing`, `test_the_cursor_view_is_unchanged_when_there_is_something_new` (`tests/test_window.py`) |
| Round 98, 2026-11-23 (`holon queues` printed "chair approve 254 waiting on the Chair" while `holon status` said 252: the count included approve stages assigned to EMPLOYEES and attributed them to the Chair -- the round-97 shape one surface over) | Following the round-97 method to the next surface: after fixing `digest`, checked whether `status`, `digest` and `queues` agree about the same number. They did not -- `queues` read **254** and `status` read **252**. Traced: `queues` counted `stage='approve' AND status IN ('ready','claimed')` -- every approve stage, whoever it is assigned to -- and printed it as "waiting on the Chair"; `awaiting_approval(vocab.CHAIR)`, which `status` uses, filters `approver='chair'`. The 2-row difference is exactly the two G1 approvals assigned to employees, who do sign their own. So the larger number was attributed to the wrong person, on a line that names him. Fixed by taking the count from the same derivation `status` uses, and by counting the employee-owned ones SEPARATELY rather than folding them in -- they are a different queue with a different owner. The line now reads `chair approve  252 waiting on the Chair (2 more with employees, who sign their own)`, and both numbers are in `--json` as `chair_approve` / `employee_approve`. Guarded at source: the derivation must be `awaiting_approval(vocab.CHAIR)`, so a future local count cannot drift from `status`. Two fixture lessons: `awaiting_approval` JOINs the parent work, so a fixture approve row needs a parent or the query never sees it; and a behavioural assertion through the subprocess fixture proved brittle where a source guard is stable, so the durable assertion is that `queues` READS the shared derivation. Separately checked `holon census`'s 5 `[undeclared]` classes (adapter, design-record, docs, skill, test, tools) and confirmed they are BY DESIGN -- the census's own docstring says the distance between the Manifest's declaration and what is on disk IS the finding, and `--check` fails only on a declared class with nothing on disk | `test_the_chair_queue_is_taken_from_the_derivation_status_uses`, `test_the_chair_queue_counts_only_open_and_claimed_approve_work` (`tests/test_queues_command.py`) |

# SECTION G-LAW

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


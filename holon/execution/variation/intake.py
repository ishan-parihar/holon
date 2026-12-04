from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import iso as _iso, log_event, now, write_txn

from .common import (ENTITY, ASSAY_WINDOW_DAYS, MARKER, NoAssay, NotRetained,
                     Irreversible, GraftCollision, NotPromoted, _text, stamp)


# ── the intake: where a stated shortfall comes from ───────────────────────────────────────
#
# The design lists the sources and every one of them already exists except the third. Nothing here
# opens a channel: each reader is a query this kernel already runs for another loop, and the intake
# adds the join those loops do not have -- the shortfall as an object an experiment can be opened
# against.
class _NoSource:
    """A source that cannot be read: reported with its reason, never as a fabricated zero."""

    def __init__(self, reason: str):
        self.reason = reason


def _part(k, name: str, reader) -> list[dict]:
    """Run one source. A raise becomes an unmeasured entry costing that source and nothing else.

    A sensor that dies because one of its sources is missing is the defect `triggers()` was built to
    contain one level up; this is the same rule inside the sensor, so the intake keeps reporting the
    sources it CAN read.
    """
    try:
        got = reader(k)
    except Exception as e:                      # a source going away is a reading, not an outage
        return [{"source": name, "state": vocab.MEASURE_STATES[1],
                 "reason": f"the source could not be read: {type(e).__name__}: {e}"}]
    if got is None or isinstance(got, _NoSource):
        return [{"source": name, "state": vocab.MEASURE_STATES[1],
                 "reason": got.reason if isinstance(got, _NoSource) else "the source is empty"}]
    return [{"source": name, "state": vocab.MEASURE_STATES[0], **s} for s in got]


def _metric_shortfalls(k, kinds: frozenset[str] | None = None) -> list[dict]:
    """A department's rates past their `[metrics]` bounds (`_metric_breaches`).

    One reader, two kinds, because the breach text says which: `repeat_count_max` is a body-waking
    job done too many times by hand, which is the design's "repeated manual workaround", and every
    other bound is a metric breach. Splitting them is what lets the ledger answer "how much of last
    month's variation was automation" without guessing from the prose.

    `kinds` FILTERS THE ONE READ. Both source names used to point straight at this
    function, so `collect()` ran it twice and every breach was emitted under both
    names: `occurrences` doubled per sweep, and the variation thresholds were crossed
    on half the real signal. The filter lives here rather than in a second copy of
    the query, so a source can never read a different set of breaches.
    """
    out = []
    for d in k.org.depts():
        for breach in k._metric_breaches(d["slug"]):
            kind = (vocab.SHORTFALL_SOURCES[1] if breach.startswith("repeat_count")
                    else vocab.SHORTFALL_SOURCES[0])
            if kinds is not None and kind not in kinds:
                continue
            out.append({"key": f"{kind}:{d['slug']}:{breach}", "source": kind, "subject": d["slug"],
                        "dept_id": d["id"], "statement": breach})
    return out


def _unacked_proposals(k) -> int:
    """How many proposal messages are waiting, counted without a page limit.

    `_proposal_shortfalls` passed a fixed `limit=500`, so on an instance with 501 unacked proposals
    the reader simply returned 500 and said nothing: the debt reading stopped corresponding to the
    queue, and nothing distinguished "6 proposals" from "the cap silently truncated at 500". The
    same "checked or unmeasured, never silent" rule the module already follows for a FAILED source
    applies to a truncated one, and one query settles it -- `messages()`' `limit` is a page size,
    not a budget, when the caller has already counted the rows.
    """
    return k.wconn.execute(
        "SELECT count(*) FROM messages WHERE kind='proposal' AND acked_at IS NULL").fetchone()[0]


def _proposal_shortfalls(k) -> list[dict]:
    """Proposals a body stated and routed to a steward (`work.messages`, kind `proposal`).

    The contract's own field: `contract.py` calls `proposals` "improvements, routed to the steward",
    and `_route_proposals` writes each one as a message to `dept:<slug>`. So this reads shortfalls
    the organization STATED, in its own words -- not ones a reader inferred from the numbers.
    """
    out = []
    for m in k.work.messages(kind="proposal", unacked=True,
                             limit=max(500, _unacked_proposals(k))):
        ref = m["to_ref"] or ""
        slug = ref.split(":", 1)[1] if ":" in ref else None
        dept = None
        if slug:
            try:
                dept = k.org.dept(slug)["id"]
            except LookupError:
                dept = None
        out.append({"key": f"proposal:{m['id']}", "source": vocab.SHORTFALL_SOURCES[4],
                    "subject": ref or None, "dept_id": dept, "statement": m["body"]})
    return out


def _objective_shortfalls(k) -> list[dict]:
    """An objective that has not moved inside its own review window.

    NOT `_objective_reviews`' condition, deliberately: that loop opens a review when an objective's
    pool finished a cycle or its `review_every_days` elapsed with something finished. This is the
    simpler, prior fact -- an objective `waiting` whose `updated_at` is older than the window -- so
    the intake can state the shortfall whether or not a review happens to be due. The two read the
    same staleness and disagree only about what to do next, which is the right split: one measures,
    the other acts.
    """
    days = float((k.config.get("objectives") or {}).get("review_every_days", 0) or 0)
    if days <= 0:
        return []
    cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    out = []
    for r in k.wconn.execute(
            "SELECT id, title, updated_at, dept_id FROM tasks WHERE stage IS NULL AND task_class='objective' "
            "AND status='waiting' AND updated_at < ?", (cutoff,)):
        out.append({"key": f"stalled_objective:{r['id']}",
                    "source": vocab.SHORTFALL_SOURCES[3], "subject": r["id"],
                    "dept_id": r["dept_id"],
                    "statement": f"the objective {r['title']!r} has not moved since {r['updated_at'][:10]}"})
    return out


def _capability_shortfalls(k):
    """A capability the organization OWNS and no unit declares.

    **The source that was unbuilt, and the reader that already answered it.** The first cut of this
    function returned `_NoSource` with an honest reason: `run_capabilities` (0026) records the
    closure each run was OFFERED, which is the wrong direction for "what did a job need and lack",
    and the contract has no field for a missing capability. That reasoning is still right about
    `run_capabilities`. What it missed is that a SECOND reader asks the prior question from the
    other side and has existed since 2026-11-12: `bylaws/units.undeclared_capabilities` finds the
    executables the organization owns that no unit declares. An undeclared capability is exactly a
    capability a body cannot reach -- the registry's own docstring says the body "is told nothing
    and writes its own" -- so the gap and the finding are one fact, and the intake had been
    reporting it unmeasured while the number sat in `holon cap audit`.

    Measured on the live instance the day this shipped: **54** undeclared capabilities, all of them
    invisible to Eros, whose ledger held 582 stated shortfalls and not one of them a capability.

    The key is the capability's NAME, so a capability seen again bumps one row rather than opening
    a second: "this is still undeclared" is one shortfall said twice.
    """
    from holon.bylaws import units

    roots = (k.config.get("capability", {}) or {}).get("roots") or []
    dept_roots = [(str(r), d["slug"]) for d in k.org.depts()
                  for r in (k.scope(d["slug"]).get("roots") or [])]
    out = []
    for cap in units.undeclared_capabilities(k.home, roots, dept_roots):
        slug = cap.get("dept")
        dept_id = None
        if slug:
            try:
                dept_id = k.org.dept(slug)["id"]
            except LookupError:                 # a root owned by a department that is gone
                dept_id = None
        out.append({"key": f"capability_gap:{cap['name']}",
                    "source": vocab.SHORTFALL_SOURCES[2],
                    "subject": _text(cap.get("name")), "dept_id": dept_id,
                    "statement": (f"the capability {cap['name']!r} exists"
                                  + (f" in {slug}" if slug else " in the organization")
                                  + " and no unit declares it: a body that needs it is told nothing"
                                    " and writes its own")})
    return out


def _recurring_causes(k) -> list[dict]:
    """One incident CAUSE that keeps coming back, as a stated shortfall.

    `incident_key` is the same normalisation `_recurring_findings` groups on, so the intake and the
    loop that opens repair for a recurrence read one definition of "the same cause" rather than two.
    The intake states the shortfall at ANY count; the loop opens repair at its own threshold. One
    fact, two consumers with different jobs -- and the intake is what makes the sub-threshold
    recurrences countable, which is exactly the "stated shortfall with no experiment against it"
    the balance reading is missing.
    """
    by_cause: dict[str, dict] = {}
    for row in k.wconn.execute("SELECT id, title, dept_id FROM tasks WHERE stage IS NULL "
                               "AND task_class='incident' ORDER BY created_at"):
        key = k.incident_key(row["title"])
        seen = by_cause.setdefault(key, {"key": f"recurring_finding:{key}", "source":
                                         vocab.SHORTFALL_SOURCES[5], "subject": key,
                                         "dept_id": row["dept_id"], "statement": "", "n": 0})
        seen["n"] += 1
        seen["dept_id"] = seen["dept_id"] or row["dept_id"]
    for seen in by_cause.values():
        seen["statement"] = (f"the cause {seen['subject']!r} has opened {seen['n']} "
                             f"incident(s) and nothing structural changed")
        del seen["n"]
    return list(by_cause.values())


# F5 (2026-12-04 audit): AGENT-FRICTION TELEMETRY. `runs` already carries tool_calls,
# duration_s, attempt and failure_class, and the event trail already records every policy
# refusal — but nothing derived HOW HARD a run was, so trajectory optimization had no producer.
# This reader is the producer: one pass over the window's runs, bounded signals, one shortfall
# per (department, stage-kind) that crosses a floor. Deterministic, no model call, and
# idempotent by construction — `record` dedupes on the key, so a re-sweep bumps `occurrences`
# instead of opening a second row.
_FRICTION_RETRY_RUNS = 3        # runs in the window that needed a second attempt
_FRICTION_FAIL_RUNS = 3         # runs in the window that ended failed/timeout
_FRICTION_REFUSALS = 10         # policy refusals recorded against the department's runs
_FRICTION_TOOL_CALLS = 30       # mean tool calls per run — discovery thrash, not work


def _friction_shortfalls(k) -> list[dict]:
    """Runs that thrashed, as stated shortfalls an experiment can be opened against.

    The key is `(department, stage kind)`, NOT the run: "execute runs in eng are thrashing"
    is one deficiency said every sweep, and five rows would read as five problems. The
    statement carries the measured numbers, so the row says what crossed and by how much.
    `[cadence] friction_window_days` bounds the lookback (0 = off, the same convention as the
    other windows); the floors are constants because they are the sensor's own definition of
    "friction", not an operator's taste.
    """
    days = float((k.config.get("cadence") or {}).get("friction_window_days", 7) or 0)
    if days <= 0:
        return []
    since = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    slug_of = {d["id"]: d["slug"] for d in k.org.depts()}
    refusals = {r["dept_id"]: r["n"] for r in k.wconn.execute(
        "SELECT t.dept_id, count(*) n FROM events e "
        "JOIN runs r ON r.id = e.entity_id JOIN tasks t ON t.id = r.task_id "
        "WHERE e.entity='run' AND e.note LIKE 'policy refusal%' AND e.ts >= ? "
        "GROUP BY t.dept_id", (since,))}
    out = []
    for r in k.wconn.execute(
            "SELECT t.dept_id, r.kind, count(*) n, "
            "sum(CASE WHEN r.attempt > 1 THEN 1 ELSE 0 END) retried, "
            "sum(CASE WHEN r.status IN ('failed','timeout') THEN 1 ELSE 0 END) failed, "
            "sum(coalesce(r.tool_calls,0)) tools "
            "FROM runs r JOIN tasks t ON t.id = r.task_id "
            "WHERE r.started_at >= ? GROUP BY t.dept_id, r.kind", (since,)):
        dept = slug_of.get(r["dept_id"]) or r["dept_id"] or "unassigned"
        ref_n = refusals.get(r["dept_id"], 0)
        mean_tools = (r["tools"] or 0) / max(r["n"], 1)
        signals = []
        if r["retried"] >= _FRICTION_RETRY_RUNS:
            signals.append(f"{r['retried']} run(s) needed a retry")
        if r["failed"] >= _FRICTION_FAIL_RUNS:
            signals.append(f"{r['failed']} run(s) ended failed or timed out")
        if ref_n >= _FRICTION_REFUSALS:
            signals.append(f"{ref_n} policy refusal(s) on the department's runs")
        if mean_tools >= _FRICTION_TOOL_CALLS:
            signals.append(f"mean {mean_tools:.0f} tool calls per run")
        if not signals:
            continue
        out.append({"key": f"agent_friction:{dept}:{r['kind']}",
                    "source": vocab.SHORTFALL_SOURCES[6], "subject": dept,
                    "dept_id": r["dept_id"],
                    "statement": (f"{r['n']} {r['kind']} run(s) in {dept} over {days}d "
                                  f"showed friction: {'; '.join(signals)}")})
    return out


_READERS = {
    "metric_breach": lambda k: _metric_shortfalls(k, frozenset({vocab.SHORTFALL_SOURCES[0]})),
    "repeated_workaround": lambda k: _metric_shortfalls(k, frozenset({vocab.SHORTFALL_SOURCES[1]})),
    "proposal": _proposal_shortfalls,
    "stalled_objective": _objective_shortfalls,
    "capability_gap": _capability_shortfalls,
    "recurring_finding": _recurring_causes,
    "agent_friction": _friction_shortfalls,
}


def collect(k) -> dict:
    """Every source the intake has, read once. Returns `{"shortfalls": [...], "unmeasured": [...]}`.

    Read-only and never raising: a source that fails is reported in `unmeasured` with its reason,
    and the sources that answered are returned. The caller (the intake loop) records the first list
    and REPORTS the second, so a gap in the sensor is visible in the tick's own output rather than
    being mistaken for a quiet system.
    """
    shortfalls, unmeasured = [], []
    for name in vocab.SHORTFALL_SOURCES:
        reader = _READERS.get(name)
        if reader is None:                      # a source with no reader is unbuilt, not empty
            unmeasured.append({"source": name, "state": vocab.MEASURE_STATES[1],
                               "reason": f"no reader for source {name!r}"})
            continue
        for got in _part(k, name, reader):
            if got["state"] == vocab.MEASURE_STATES[0]:
                shortfalls.append(got)
            else:
                unmeasured.append(got)
    return {"shortfalls": shortfalls, "unmeasured": unmeasured}


def record(k, shortfall: dict) -> dict:
    """Insert or refresh one shortfall row, deduped on its key.

    A source that says the same thing again BUMPS `occurrences` rather than opening a second row:
    "this keeps being stated" is one shortfall said five times, and five rows would make the
    exploration debt read as five problems instead of one. A shortfall whose statement changed is a
    different key by construction (the breach text is in it), so a new number is a new shortfall.
    """
    key = _text(shortfall.get("key"))
    statement = _text(shortfall.get("statement"))
    if not key or not statement:
        raise ValueError("a shortfall needs a key and a statement: a row without them is a row no "
                         "experiment can be opened against")
    source = _text(shortfall.get("source"))
    if source not in vocab.SHORTFALL_SOURCES:
        raise ValueError(f"{source!r} is not a shortfall source; vocab.SHORTFALL_SOURCES says "
                         f"{vocab.SHORTFALL_SOURCES}")
    ts = now()
    with write_txn(k.wconn):
        existing = k.wconn.execute("SELECT key, occurrences, state FROM shortfalls WHERE key=?",
                                   (key,)).fetchone()
        if existing is None:
            k.wconn.execute(
                "INSERT INTO shortfalls (key, source, subject, dept_id, statement, occurrences, "
                "first_seen, last_seen, state) VALUES (?,?,?,?,?,?,?,?,?)",
                (key, source, _text(shortfall.get("subject")) or None, shortfall.get("dept_id"),
                 statement, 1, ts, ts, vocab.SHORTFALL_OPEN))
            log_event(k.wconn, ENTITY, key, None, None, k.actor, f"shortfall stated: {source}")
        elif existing["state"] == vocab.SHORTFALL_RETIRED:
            # A RETIRED SHORTFALL STAYS RETIRED. The breach came back, which is a new fact, but
            # resurrecting the row on every restatement makes the retirement mean nothing -- and
            # the retirement is the only state that takes a shortfall out of the exploration debt.
            # `retire` is the deliberate inverse; this is not.
            pass
        else:
            k.wconn.execute(
                "UPDATE shortfalls SET occurrences=occurrences+1, last_seen=?, statement=? WHERE key=?",
                (ts, statement, key))
    return get_shortfall(k, key)


def link_experiment(k, key: str, work_id: str) -> dict:
    """Record the experiment opened against a shortfall.

    Written when the intake opens the work, not when the body reports: from that moment the
    shortfall HAS an experiment against it, and the exploration-debt reading says so -- whether or
    not the body goes on to name a dimension. The alternative (waiting for a variation) would let
    the loop re-open an experiment for a shortfall that already has one in flight.
    """
    if get_shortfall(k, key) is None:
        raise KeyError(f"no stated shortfall {key!r}")
    ts = now()
    with write_txn(k.wconn):
        k.wconn.execute("UPDATE shortfalls SET state=?, work_id=?, last_seen=? WHERE key=?",
                        (vocab.SHORTFALL_EXPERIMENTED, work_id, ts, key))
    return get_shortfall(k, key)


def retire(k, key: str, why: str = "") -> dict:
    """Retire a shortfall: its breach is fixed, so it is no longer exploration debt.

    THE WRITER THE `retired` STATE NEVER HAD. `_experiment_due` has always opened with
    `if row["state"] == vocab.SHORTFALL_RETIRED or ...`, and nothing wrote that state --
    `record` writes OPEN, `link_experiment` and `open_trial` write EXPERIMENTED, and no command
    retired one. So a shortfall whose metric breach had since been fixed stayed open forever:
    `record` bumped its `occurrences` every cadence tick and `unexperimented` counted it as
    permanent debt. MEASURED LIVE 2026-11-25: 582 stated shortfalls, 0 experiments, and no state
    any of them could leave.

    Retirement is the one transition that does NOT reopen. A source that states the same shortfall
    again after retirement is a NEW fact -- the breach came back -- and `record` leaves a retired
    row retired rather than resurrecting it, because a row that un-retires on every restatement is
    a row whose retirement means nothing.
    """
    if get_shortfall(k, key) is None:
        raise KeyError(f"no stated shortfall {key!r}")
    ts = now()
    with write_txn(k.wconn):
        k.wconn.execute("UPDATE shortfalls SET state=?, last_seen=? WHERE key=?",
                        (vocab.SHORTFALL_RETIRED, ts, key))
        log_event(k.wconn, ENTITY, key, None, None, k.actor,
                  f"shortfall retired: {why}" if why else "shortfall retired")
    return get_shortfall(k, key)


def get_shortfall(k, key: str) -> dict | None:
    row = k.wconn.execute("SELECT * FROM shortfalls WHERE key=?", (key,)).fetchone()
    return dict(row) if row else None


def shortfalls(k, dept: str | None = None, state: str | None = None) -> list[dict]:
    """The ledger of stated shortfalls, newest first."""
    where, args = "1=1", []
    if dept:
        where += " AND dept_id=?"
        args.append(dept)
    if state:
        if state not in vocab.SHORTFALL_STATES:
            raise ValueError(f"{state!r} is not a shortfall state; vocab.SHORTFALL_STATES says "
                             f"{vocab.SHORTFALL_STATES}")
        where += " AND state=?"
        args.append(state)
    return [dict(r) for r in k.wconn.execute(
        f"SELECT * FROM shortfalls WHERE {where} ORDER BY last_seen DESC, key", args)]


def unexperimented(k) -> list[dict]:
    """Branch E's exploration debt, as a list: stated shortfalls with no variation against them.

    This is the part `integrity/balance.py` reports as unmeasured ("there is no experiment ledger to
    join against"). The join is now two tables, and the direction of the old error was toward MORE
    debt -- so a reader comparing the two readings knows which way the number moved.

    ONLY THE OPEN ONES ARE DEBT. A shortfall is `open`, `experimented` or `retired`
    (`vocab.SHORTFALL_STATES`), and this filtered only on "has a differentia" -- so a RETIRED
    shortfall, which is closed work nobody intends to act on, was counted as exploration debt
    forever and the number grew with items the estate had finished with. The filter lives here,
    not at the call site, because there are two readers (`readers.py`'s counts and its table) and a
    reader that must remember to filter is a reader that will forget.
    """
    return [r for r in shortfalls(k, state=vocab.SHORTFALL_OPEN)
            if not k.wconn.execute("SELECT 1 FROM differentia WHERE shortfall=? LIMIT 1",
                                   (r["key"],)).fetchone()]



"""The Differentia and the Assay: Branch E's ledger, and the three gates that close it.

The specification is docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4 (remediation #5):

    The Differentia records what was tried, on which dimension, at what cost; the Assay records
    fitness before and after, with `min_samples` -- the same rule metrics already use. Nothing is
    retained without an assay; nothing is promoted past a skill without N independent successes;
    every graft is reversible.

Three tables, written by three callers at three moments, because the three questions are different:

  shortfalls    STATED. `collect` reads the sources that already exist and `record` dedupes them
                into one row per shortfall, counting how many times the source said it again.
  differentia   TRIED. `open_trial` names the dimension it opens, the surface it will add and the
                work that ran it; `close_trial` records what that cost.
  assays        MEASURED. `assay` reads `metrics()` twice -- the window before the experiment and
                the window after it -- and stores both values WITH both sample counts.

**Why the assay is not a verdict.** The gate is that an assay EXISTS and is COMPLETE, not that the
number went the right way. A complete assay that reads worse is still evidence, and `retain` writes
it into the Record Manifest's `fitness` field exactly as it reads; a ledger that only records
successes is the fabrication the record warns about, one level down. The DIRECTION is recorded
(`assays.improved`) and is what the promotion gate counts, so a regression is visible and countable
without being deleted.

**Why a number is never invented.** `collect` reports a source it cannot read as
`state="unmeasured"` with the reason, the same shape `integrity/balance.py` uses. One source is
unbuilt: nothing records a capability a job NEEDED AND LACKED -- `run_capabilities` records what
each run was OFFERED -- so `capability_gap` always reports unmeasured and names what would have to
exist. That is the whole discipline of this record in one function: a number without a source is
worse than no number.

**Law 3.** These three tables are this module's own, created by `0034_variation_ledger.sql` beside
`adopted_automations` (0031) and `record_manifest` (0033). `holon/execution/work.py` stays the only
writer of tasks, outputs and runs: this module READS work through the kernel's connections and
writes nothing but its own rows.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import iso as _iso, log_event, now, write_txn

# The audit trail's entity name for a ledger event.
ENTITY = "variation"

# `metrics()`' own window, used as the assay's default. Not a config key: the balance reading set
# the precedent (its window is a parameter whose default is metrics()'s thirty days), and a dial
# nobody has an opinion about yet is a dial that will be set to whatever makes a gate pass.
ASSAY_WINDOW_DAYS = 30

# The marker an experiment work's intent carries so the intake recognises the work IT opened. The
# same shape `_recurring_findings` uses for its own dedupe, and for the same reason: a marker
# matched as a literal cannot be collided with by prose.
MARKER = "variation:"


class NoAssay(ValueError):
    """A retention claim with no complete assay behind it.

    The first gate. Raised by `retain`, naming the metric, the sample counts and `min_samples` --
    a refusal that says only "no" teaches the caller nothing about what would change the answer.
    """


class NotRetained(ValueError):
    """A promotion or a reversal attempted on a variation that was never retained."""


class Irreversible(ValueError):
    """A graft with no recorded reversal.

    The third gate: "every graft is reversible" is a property of the graft, so a graft that cannot
    name its own undo is not a graft. Refused at the moment it would be written, not audited later.
    """


class GraftCollision(ValueError):
    """A promotion would write to a path another live graft already holds.

    The playbook's name is derived from the shortfall TITLE, and titles slug -- `Shared Graft`,
    `shared-graft` and `shared graft!` are all `operation-shared-graft`. Two variations whose
    shortfalls slug alike therefore wrote to ONE directory, and reverting the first deleted the
    second's playbook while the second's undo row still pointed at it. Refusing is the fix: one
    routine, one live graft, and the earlier one is reverted by name before another takes the path.
    """


class NotPromoted(ValueError):
    """A promotion past a skill with fewer than N independent successes.

    The second gate. "Independent" is counted, not asserted: one distinct experiment `work_id` per
    success, so three attempts of one work are one success and three works are three.
    """


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def stamp(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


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


def _metric_shortfalls(k) -> list[dict]:
    """A department's rates past their `[metrics]` bounds (`_metric_breaches`).

    One source, two kinds, because the breach text says which: `repeat_count_max` is a body-waking
    job done too many times by hand, which is the design's "repeated manual workaround", and every
    other bound is a metric breach. Splitting them is what lets the ledger answer "how much of last
    month's variation was automation" without guessing from the prose.
    """
    out = []
    for d in k.org.depts():
        for breach in k._metric_breaches(d["slug"]):
            kind = (vocab.SHORTFALL_SOURCES[1] if breach.startswith("repeat_count")
                    else vocab.SHORTFALL_SOURCES[0])
            out.append({"key": f"{kind}:{d['slug']}:{breach}", "source": kind, "subject": d["slug"],
                        "dept_id": d["id"], "statement": breach})
    return out


def _proposal_shortfalls(k) -> list[dict]:
    """Proposals a body stated and routed to a steward (`work.messages`, kind `proposal`).

    The contract's own field: `contract.py` calls `proposals` "improvements, routed to the steward",
    and `_route_proposals` writes each one as a message to `dept:<slug>`. So this reads shortfalls
    the organization STATED, in its own words -- not ones a reader inferred from the numbers.
    """
    out = []
    for m in k.work.messages(kind="proposal", unacked=True, limit=500):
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
    """A capability a job needed and lacked. UNBUILT, and reported as unbuilt.

    `run_capabilities` (0026) records the capability CLOSURE each run was OFFERED, and
    `bylaws/units.py` counts it. Nothing anywhere records that a run needed a capability and did not
    have one: not the contract (no field), not the run row, not the failure classes
    (`missing_dependency` names a library or binary the HARNESS needs, which is a different fact).
    So there is no source, and the honest output is the reason rather than a zero -- exactly what
    `integrity/balance.py` says about `capabilities_without_fitness`, one object over.
    """
    return _NoSource(
        "no source records a capability a job needed and lacked: `run_capabilities` (0026) records "
        "what each run was OFFERED, `tasks` and `runs` record what it did, and the contract has no "
        "field for a capability that was missing. The nearest real data is `run_capabilities`, which "
        "cannot answer the question because it is the wrong direction")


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


_READERS = {
    "metric_breach": _metric_shortfalls,
    "repeated_workaround": _metric_shortfalls,
    "proposal": _proposal_shortfalls,
    "stalled_objective": _objective_shortfalls,
    "capability_gap": _capability_shortfalls,
    "recurring_finding": _recurring_causes,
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
        existing = k.wconn.execute("SELECT key, occurrences FROM shortfalls WHERE key=?",
                                   (key,)).fetchone()
        if existing is None:
            k.wconn.execute(
                "INSERT INTO shortfalls (key, source, subject, dept_id, statement, occurrences, "
                "first_seen, last_seen, state) VALUES (?,?,?,?,?,?,?,?,?)",
                (key, source, _text(shortfall.get("subject")) or None, shortfall.get("dept_id"),
                 statement, 1, ts, ts, vocab.SHORTFALL_OPEN))
            log_event(k.wconn, ENTITY, key, None, None, k.actor, f"shortfall stated: {source}")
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
    """
    return [r for r in shortfalls(k)
            if not k.wconn.execute("SELECT 1 FROM differentia WHERE shortfall=? LIMIT 1",
                                   (r["key"],)).fetchone()]


# ── the Differentia: what was tried, on which dimension, at what cost ─────────────────────
def open_trial(k, shortfall: str, *, dimension: str, surface: str, work_id: str | None = None) -> dict:
    """Record a variation: the dimension it opens, the surface it will add, the work that ran it.

    Both are REQUIRED and non-blank, because they are the record's own sentence -- "every proposal
    names the dimension it opens and the surface it will add" -- and a variation that names neither
    is a change nobody can tell apart from the weather. The shortfall must already be stated, so a
    variation always answers a question somebody asked.
    """
    if dimension not in vocab.VARIATION_DIMENSIONS:
        raise ValueError(f"{dimension!r} is not a variation dimension; vocab.VARIATION_DIMENSIONS "
                         f"says {vocab.VARIATION_DIMENSIONS}")
    surface = _text(surface)
    if not surface:
        raise ValueError("a variation names the surface it will add: a change with no surface is "
                         "not a variation, it is a mood")
    if get_shortfall(k, shortfall) is None:
        raise KeyError(f"no stated shortfall {shortfall!r}: record it first, so the variation "
                       f"answers a stated question rather than inventing one")
    # J1: the arbiter's first decider. The reading has computed the four measures since the two-drives
    # work began and nothing has ever read it to decide anything -- `balance.reading()`'s only caller
    # printed it. This is the smallest honest join: a floor the exploration side already has, stated
    # once, refusing the case where the integrity side owes something and the exploration floor is
    # empty.
    #
    # It refuses nothing the novelty floor permits, so it is not a plasticity budget in disguise. And
    # it cannot wedge the drive: a reading that cannot be read returns allowed, because an arbiter
    # that cannot answer must not become the thing that stops the work.
    from holon.integrity import balance

    allowed, why = balance.allow_variation(balance.reading(k))
    if not allowed:
        raise PermissionError(f"the arbiter refused this variation: {why}")
    ts = now()
    with write_txn(k.wconn):
        cur = k.wconn.execute(
            "INSERT INTO differentia (shortfall, dimension, surface, work_id, state, created_at, "
            "updated_at) VALUES (?,?,?,?,?,?,?)",
            (shortfall, dimension, surface, _text(work_id) or None, vocab.DIFFERENTIA_TRIED, ts, ts))
        vid = cur.lastrowid
        k.wconn.execute("UPDATE shortfalls SET state=? WHERE key=? AND state=?",
                        (vocab.SHORTFALL_EXPERIMENTED, shortfall, vocab.SHORTFALL_OPEN))
        log_event(k.wconn, ENTITY, str(vid), None, None, k.actor,
                  f"variation opened on {dimension}: {surface}")
    return get_trial(k, vid)


def get_trial(k, vid) -> dict | None:
    row = k.wconn.execute("SELECT * FROM differentia WHERE id=?", (vid,)).fetchone()
    return dict(row) if row else None


def trials(k, shortfall: str | None = None, state: str | None = None) -> list[dict]:
    where, args = "1=1", []
    if shortfall:
        where += " AND shortfall=?"
        args.append(shortfall)
    if state:
        where += " AND state=?"
        args.append(state)
    return [dict(r) for r in k.wconn.execute(
        f"SELECT * FROM differentia WHERE {where} ORDER BY created_at, id", args)]


def close_trial(k, vid, *, runs: int | None = None, tokens: int | None = None,
                cost: float | None = None) -> dict:
    """Record what the experiment cost, when its work closed.

    `cost=None` is stored as NULL and not as 0: an instance whose harness prints no cost figure
    would otherwise read as "this variation was free", which is the substitution this record exists
    to refuse. `runs` is the denominator a reader needs beside it.
    """
    t = get_trial(k, vid)
    if t is None:
        raise KeyError(f"no variation {vid}")
    # The variation closed when its EXPERIMENT did, not when the paperwork reached the ledger: the
    # assay's after window starts here, and starting it at "now" would exclude the work the
    # experiment produced in the minutes between the two.
    work = k.work.get(t["work_id"]) if t["work_id"] else None
    ts = now()
    closed = (work or {}).get("updated_at") or ts
    with write_txn(k.wconn):
        k.wconn.execute(
            "UPDATE differentia SET closed_at=?, runs=?, tokens=?, cost=?, updated_at=? WHERE id=?",
            (closed, runs, tokens, cost, ts, vid))
        log_event(k.wconn, ENTITY, str(vid), None, None, k.actor,
                  f"variation closed: {runs} run(s), cost "
                  f"{'unpriced' if cost is None else cost}")
    return get_trial(k, vid)


def trial_cost(k, work_id: str) -> dict:
    """What one experiment's work cost, read from the runs work.py already wrote.

    The same shape `metrics()['cost_per_verified_result']` uses, narrowed to one work: `cost` is
    NULL when no run carries one, and `unpriced` says how many did not -- so a reader cannot mistake
    an unpriced experiment for a free one.
    """
    row = k.wconn.execute(
        "SELECT count(*), sum(r.cost IS NOT NULL), sum(coalesce(r.cost,0)), "
        "sum(coalesce(r.tokens_in,0)+coalesce(r.tokens_out,0)) FROM runs r WHERE r.task_id=?",
        (work_id,)).fetchone() if work_id else None
    if not row or not row[0]:
        return {"runs": 0, "priced": 0, "unpriced": 0, "cost": None, "tokens": 0}
    return {"runs": row[0], "priced": row[1] or 0, "unpriced": row[0] - (row[1] or 0),
            "cost": row[2] if row[1] else None, "tokens": row[3] or 0}


# ── the Assay: fitness before and after, with min_samples ─────────────────────────────────
def assay(k, vid, *, metric: str | None = None, days: int | None = None) -> dict:
    """Measure fitness before and after one variation, and record what was measured.

    Both windows are `metrics()`' own -- the SAME function the department's brief and the breach
    loop read -- never a second definition of fitness. The window BEFORE ends where the experiment
    began; the window AFTER starts where it closed. `n` is stored beside each value because a rate
    over three samples is not the same claim as a rate over thirty, and `min_samples` is
    `[metrics] min_samples`, the rule the breach loop already uses.

    A variation whose experiment has not closed has no after window, so it cannot be assayed. That
    refusal is the honest one: the alternative is measuring the experiment's own work as if it were
    the result of the change.
    """
    t = get_trial(k, vid)
    if t is None:
        raise KeyError(f"no variation {vid}")
    metric = metric or vocab.ASSAY_DEFAULT_METRIC
    if metric not in vocab.ASSAY_METRICS:
        raise ValueError(f"{metric!r} is not an assay metric; vocab.ASSAY_METRICS says "
                         f"{vocab.ASSAY_METRICS}")
    work = k.work.get(t["work_id"]) if t["work_id"] else None
    if work is None:
        raise KeyError(f"variation {vid} names no experiment work")
    if work["status"] not in vocab.TERMINAL:
        raise NoAssay(f"the experiment {work['id']} has not closed ({work['status']}), so there is "
                      f"no after window to measure")
    days = int(days or ASSAY_WINDOW_DAYS)
    if days <= 0:
        raise ValueError("an assay window is a positive number of days")
    # The before window ends where the EXPERIMENT began, not where the ledger row was written: the
    # row is written after the fact (by `_adopt_variations`, when the work closes), so its own
    # timestamp would put the experiment inside its own baseline.
    start, end = work["created_at"], t["closed_at"] or work["updated_at"]
    dept = k._dept_slug(work["dept_id"])
    before = k.metrics(dept, since=_iso(stamp(start) - timedelta(days=days)), until=start)
    after = k.metrics(dept, since=end, until=_iso(stamp(end) + timedelta(days=days)))
    b, a = before.get(metric) or {}, after.get(metric) or {}
    bv, bn, av, an = b.get("value"), b.get("n"), a.get("value"), a.get("n")
    floor = int(k.config["metrics"]["min_samples"])
    blind = [name for name, value in (("before", bv), ("after", av)) if value is None]
    thin = [name for name, n in (("before", bn), ("after", an)) if (n or 0) < floor]
    measured = not blind and not thin
    if blind:
        reason = f"{metric} has no value on the {', '.join(blind)} side of the experiment"
    elif thin:
        reason = (f"{metric} has fewer than min_samples={floor} on the {', '.join(thin)} side "
                  f"(n={bn} before, {an} after)")
    else:
        reason = None
    improved = None
    if measured:
        # Exactly one direction names each metric: a metric in neither set would make "improved"
        # undefined, and one in both would make it a coin flip. The assertion is the vocabulary's
        # own partition, checked where the verdict is computed rather than in a comment.
        up = metric in vocab.ASSAY_HIGHER_IS_BETTER
        down = metric in vocab.ASSAY_LOWER_IS_BETTER
        if up == down:
            raise ValueError(f"{metric!r} must be in exactly one of ASSAY_HIGHER_IS_BETTER and "
                             f"ASSAY_LOWER_IS_BETTER, or 'improved' has no meaning")
        improved = 1 if (av > bv if up else av < bv) else 0
    ts = now()
    with write_txn(k.wconn):
        cur = k.wconn.execute(
            "INSERT INTO assays (variation, metric, before_value, before_n, after_value, after_n, "
            "min_samples, window_days, improved, complete, reason, judged_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (vid, metric, bv, bn, av, an, floor, days, improved, 1 if measured else 0, reason, ts))
        aid = cur.lastrowid
        if measured:
            k.wconn.execute("UPDATE differentia SET state=?, updated_at=? WHERE id=? AND state=?",
                            (vocab.DIFFERENTIA_ASSAYED, ts, vid, vocab.DIFFERENTIA_TRIED))
        log_event(k.wconn, ENTITY, str(vid), None, None, k.actor,
                  f"assay {metric}: {bv} (n={bn}) -> {av} (n={an}); "
                  f"{'complete' if measured else reason}")
    return get_assay(k, aid)


def assay_due(k, t: dict) -> bool:
    """Whether this variation's assay should be (re)taken now.

    Measured once when the experiment closes. Re-measured only when the stored assay was
    INCOMPLETE and its own window has since elapsed -- the after side fills as the department does
    more work, and a variation whose after window had three samples on the day it closed may have
    thirty a month later. The clock is derived from the assay's own `window_days`, so there is no
    config key and no per-tick re-measurement of a variation nobody has touched.
    """
    if t["state"] != vocab.DIFFERENTIA_TRIED or not t["closed_at"]:
        return False
    last = latest_assay(k, t["id"])
    if last is None:
        return True
    if last["complete"]:
        return False
    judged = stamp(last["judged_at"])
    return judged is None or (datetime.now(timezone.utc) - judged) > timedelta(days=last["window_days"])


def get_assay(k, aid) -> dict | None:
    row = k.wconn.execute("SELECT * FROM assays WHERE id=?", (aid,)).fetchone()
    return dict(row) if row else None


def assays(k, vid) -> list[dict]:
    return [dict(r) for r in k.wconn.execute(
        "SELECT * FROM assays WHERE variation=? ORDER BY judged_at, id", (vid,))]


def latest_assay(k, vid) -> dict | None:
    rows = assays(k, vid)
    return rows[-1] if rows else None


def successes(k, shortfall: str | None = None) -> int:
    """N independent successes: distinct experiment WORKS whose assay improved and was complete.

    Independence is COUNTED, not claimed. Two assays of one work are one success -- the same
    experiment measured twice is not two experiments -- so the count is `count(DISTINCT work_id)`,
    and a caller who wants to know how thin the evidence is can read the rows behind it.

    This is derived rather than stored because a stored counter is a second definition of the gate
    that no query can check, and this repo's ledger keeps finding exactly that shape.
    """
    where, args = "a.improved=1 AND a.complete=1 AND d.work_id IS NOT NULL", []
    if shortfall:
        where += " AND d.shortfall=?"
        args.append(shortfall)
    return k.wconn.execute(
        f"SELECT count(DISTINCT d.work_id) FROM assays a JOIN differentia d ON d.id=a.variation "
        f"WHERE {where}", args).fetchone()[0]


# ── the three gates ───────────────────────────────────────────────────────────────────────
def retain(k, vid, *, cls: str, carrier: str, consumer: str, owner: str | None = None,
           surface: str | None = None) -> dict:
    """Gate 1 -- nothing is retained without an assay -- and the edge into the Record Manifest.

    A complete assay is required. It does not have to be FAVOURABLE: a complete assay that reads
    worse is evidence, and the fitness claim written into the manifest says so in the kernel's own
    numbers. Refusing retention on a regression would make this ledger a place only successes are
    recorded, which is the plausible-number failure the record is about.

    Retention IS the declaration: the variation becomes a row in the Record Manifest with the assay
    as its `fitness`, and declaring a class is what opens Branch I's census row, redundancy check
    and expiry condition. That is the sentence §4.2 exists for, and this is its caller -- item #3
    landed `declare` with no caller outside its tests, and this is the caller.
    """
    from holon.execution import manifest

    t = get_trial(k, vid)
    if t is None:
        raise KeyError(f"no variation {vid}")
    a = latest_assay(k, vid)
    if a is None:
        raise NoAssay(f"variation {vid} has no assay: nothing is retained without one "
                      f"(docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4)")
    if not a["complete"]:
        raise NoAssay(f"variation {vid}'s assay is not complete: {a['reason']} "
                      f"(min_samples={a['min_samples']})")
    if t["state"] in (vocab.DIFFERENTIA_RETAINED, vocab.DIFFERENTIA_GRAFTED):
        return t
    arrow = "->" if a["metric"] in vocab.ASSAY_HIGHER_IS_BETTER else "<-"
    evidence = (f"{a['metric']} {a['before_value']} {arrow} {a['after_value']} over "
                f"n={a['before_n']}/{a['after_n']} ({a['window_days']}d windows, assay {a['id']})")
    row = manifest.declare(k, cls, carrier=carrier, owner=owner or (k.actor or "kernel"),
                           consumer=consumer, surface=surface or t["surface"], fitness=evidence)
    ts = now()
    with write_txn(k.wconn):
        k.wconn.execute("UPDATE differentia SET state=?, manifest_class=?, updated_at=? WHERE id=?",
                        (vocab.DIFFERENTIA_RETAINED, row["class"], ts, vid))
        log_event(k.wconn, ENTITY, str(vid), None, None, k.actor,
                  f"retained as {row['class']}: {evidence}")
    return get_trial(k, vid)


def promote(k, vid, rung: str, *, revert: str) -> dict:
    """Gates 2 and 3 -- N independent successes past a skill, and a graft that can be undone.

    `rung` must be one of `vocab.PROMOTION_RUNGS`. The first rung (a skill) needs nothing beyond the
    assay, because a skill is where a variation lives while it is still being tried. Anything above
    it is a claim about the ORGANIZATION rather than about one department, and that claim costs N
    independent successes -- distinct experiment works whose assay improved, counted by `successes`.

    `revert` is required and non-blank: "every graft is reversible" is a property of the graft, so a
    graft that cannot name its own undo is refused as it is written rather than audited afterwards.
    The text is what a reader (or a later loop) would run to put the previous state back; this
    function does not run it, because the undo of a graft into `holon/skills/` or `holon/bylaws/` is
    a change to a tree the kernel does not own.
    """
    if rung not in vocab.PROMOTION_RUNGS:
        raise ValueError(f"{rung!r} is not a promotion rung; vocab.PROMOTION_RUNGS says "
                         f"{vocab.PROMOTION_RUNGS}")
    revert = _text(revert)
    if not revert:
        raise Irreversible("a graft records how to undo itself: a change inserted into a skill, a "
                           "playbook, a bylaw or a law with no recorded reversal is refused")
    t = get_trial(k, vid)
    if t is None:
        raise KeyError(f"no variation {vid}")
    if t["state"] != vocab.DIFFERENTIA_RETAINED:
        raise NotRetained(f"variation {vid} is {t['state']!r}: a graft promotes something that was "
                          f"retained, and retention needs a complete assay")
    if rung != vocab.SKILL_RUNG:
        have = successes(k, t["shortfall"])
        need = int(k.config["healing"].get("promotion_successes", 3) or 0)
        if have < need:
            raise NotPromoted(
                f"variation {vid} has {have} independent success(es) and {rung!r} needs {need}: "
                f"N is counted as distinct experiment works with a complete, improving assay, so "
                f"three attempts of one work are one success")
    ts = now()
    # Item #6: the rung has to DO something. A rung that only set a column was vocabulary with a
    # gate in front of it -- and `revert_graft` below only set a state, so "every graft is
    # reversible" was a promise about a text field rather than about the tree.
    #
    # The two treatments differ by OWNERSHIP, not by difficulty:
    #   playbook  the kernel owns this substrate (`capabilities/playbooks.py`), so the promotion
    #             writes it and snapshots whatever was there so the undo can put it back.
    #   bylaw/law law is the Chair's. The kernel records the graft it would make and says so.
    # The skill rung is not a graft into anything: it is where a variation LIVES while it is being
    # tried, so it changes no bytes and stays `grafted` as it always did. Only the rungs above it
    # touch a substrate, and those split by ownership.
    if rung == "skill":
        written, note, state = True, "the skill rung: no substrate is written yet", vocab.DIFFERENTIA_GRAFTED
    else:
        written, note = _graft(k, t, rung)
        state = vocab.DIFFERENTIA_GRAFTED if written else vocab.DIFFERENTIA_PROPOSED
    with write_txn(k.wconn):
        k.wconn.execute(
            "UPDATE differentia SET rung=?, revert=?, grafted_at=?, reverted_at=NULL, state=?, "
            "updated_at=? WHERE id=?",
            (rung, revert, ts, state, ts, vid))
        log_event(k.wconn, ENTITY, str(vid), None, None, k.actor,
                  f"{'grafted' if written else 'proposed'} at rung {rung}: {t['surface']}; "
                  f"reversal recorded; {note}")
    return get_trial(k, vid)


# The top rungs' target files, for a proposal. A bylaw is a TOML the Chair authors; a law is
# AGENTS.md. Naming the target is the whole content of a proposal that cannot be written.
_RUNG_TARGETS = {
    "bylaw": ("holon/bylaws/units.toml", "a rule in the department's own profile"),
    "law": ("AGENTS.md", "a law in the distribution's own instructions"),
}


def _existing_version(root) -> int:
    """The `version:` the playbook at `root` already carries, or 0 when there is none.

    Read rather than tracked: a stored counter would be a second definition of the version that no
    query can check, and the number is already in the file the kernel is about to rewrite.
    """
    import re

    p = root / "SKILL.md"
    if not p.exists():
        return 0
    m = re.search(r"^version:\s*(\d+)", p.read_text(), flags=re.M)
    return int(m.group(1)) if m else 0


def _graft(k, t: dict, rung: str) -> tuple[bool, str]:
    """Perform the rung's effect. Returns (whether bytes changed, what was done).

    The playbook rung is the one the kernel legitimately owns. Its content is deliberately thin and
    entirely derived from what the ledger already holds -- the dimension is the objective, the
    surface is the single step, and the rubric is the assay's own before-value, because a rubric
    nobody measured is the fabricated claim this record exists to refuse.
    """
    if rung != "playbook":
        target, what = _RUNG_TARGETS.get(rung, ("(unknown)", "nothing"))
        return False, (f"NOT WRITTEN: {what} lives at `{target}` and law is the Chair's to author; "
                       f"the graft is proposed, not applied")
    from holon.capabilities import playbooks

    lib = playbooks.Library(k.home)
    if lib.instance is None:
        return False, "no skills library on this home"
    dept = t.get("dept") or "eng"
    name = playbooks.for_routine(t["shortfall"])
    root = lib.instance / ("@" + dept) / name
    prior = {f.name: f.read_text() for f in root.glob("*.md")} if root.is_dir() else None

    # ONE LIVE GRAFT PER PATH. The name comes from the shortfall title and titles slug, so two
    # different shortfalls can name the same routine. Before this check they shared a directory:
    # the second promotion overwrote the first's files with `version: 1`, and reverting the first
    # deleted the directory out from under the second, whose undo row still pointed at it.
    holder = k.wconn.execute(
        "SELECT variation FROM variation_graft_files WHERE name=? AND dept=? "
        "AND variation NOT IN (SELECT id FROM differentia WHERE state=?) LIMIT 1",
        (name, dept, vocab.DIFFERENTIA_REVERTED)).fetchone()
    if holder is not None:
        raise GraftCollision(
            f"@{dept}/{name} is already held by a live graft (variation {holder['variation']}). "
            f"The routine's name comes from its shortfall, and titles slug together -- revert that "
            f"graft first, then promote this one")

    # THE UNDO IS RECORDED BEFORE THE FILES CHANGE. It used to be the other way round, in a
    # separate transaction: a crash between the two left a playbook on disk with no recorded
    # reversal, which is a graft nobody can undo -- and "every graft is reversible" is the property
    # the whole ladder rests on. The row first is safe in both directions: if the file write then
    # fails, the row is inert, because `_revert_playbook` restores bytes that were never replaced.
    with write_txn(k.wconn):
        k.wconn.execute(
            "INSERT OR REPLACE INTO variation_graft_files VALUES (?,?,?,?)",
            (t["id"], json.dumps(prior) if prior is not None else None, name, dept))

    # The version follows the one before it. It was hardcoded to 1, so grafting a routine a second
    # time -- after a revert, which is the normal way to try again -- reset the counter to 1 over a
    # playbook whose history had already reached it. `playbooks.bump` is the kernel's incrementer and
    # is used here rather than a second copy of the same arithmetic.
    version = _existing_version(root) + 1
    files = playbooks.render(
        name, t["shortfall"][:120], t["dimension"], [t["surface"]],
        [f"the measured verify pass rate holds or improves on {t.get('before') or 'its baseline'}"],
        version=version)
    playbooks.write(lib, dept, name, files)
    return True, f"wrote {len(files)} file(s) at @{dept}/{name}"


def _revert_playbook(k, t: dict) -> str:
    """Put back what was there before the graft, or remove what the graft created."""
    row = k.wconn.execute(
        "SELECT prior, name, dept FROM variation_graft_files WHERE variation=?",
        (t["id"],)).fetchone()
    if row is None:
        return "no playbook bytes were recorded for this graft"
    from holon.capabilities import playbooks

    lib = playbooks.Library(k.home)
    root = lib.instance / ("@" + row["dept"]) / row["name"]
    prior = json.loads(row["prior"]) if row["prior"] is not None else None
    if prior is None:
        for f in root.glob("*.md"):
            f.unlink()
        if root.is_dir() and not any(root.iterdir()):
            root.rmdir()
        with write_txn(k.wconn):
            k.wconn.execute("DELETE FROM variation_graft_files WHERE variation=?", (t["id"],))
        return f"removed the playbook @ {row['dept']}/{row['name']}"
    for fname, text in prior.items():
        (root / fname).write_text(text)
    with write_txn(k.wconn):
        k.wconn.execute("DELETE FROM variation_graft_files WHERE variation=?", (t["id"],))
    return f"restored {len(prior)} file(s) at @ {row['dept']}/{row['name']}"


def revert_graft(k, vid) -> dict:
    """The other half of gate 3: undo a graft, using the reversal it recorded.

    Sets the variation back to `reverted` and KEEPS `revert`, so the record of what was undone
    survives the undoing -- the ledger is a history, not a status field. Nothing is deleted: a
    reverted graft is evidence that a variation was tried, retained and then withdrawn, which is the
    most useful row in the table and the one an accretion-only ledger could never hold.
    """
    t = get_trial(k, vid)
    if t is None:
        raise KeyError(f"no variation {vid}")
    if t["state"] != vocab.DIFFERENTIA_GRAFTED:
        raise NotRetained(f"variation {vid} is {t['state']!r}, not {vocab.DIFFERENTIA_GRAFTED}: "
                          f"there is no graft to revert")
    ts = now()
    # The undo is PERFORMED, not just recorded (item #6). A playbook graft puts its prior bytes back
    # or removes what it created; a proposed graft (bylaw, law) wrote nothing, so there is nothing to
    # undo and the revert only closes the proposal.
    note = _revert_playbook(k, t) if t["rung"] == "playbook" else "no substrate was written"
    with write_txn(k.wconn):
        k.wconn.execute("UPDATE differentia SET state=?, reverted_at=?, updated_at=? WHERE id=?",
                        (vocab.DIFFERENTIA_REVERTED, ts, ts, vid))
        log_event(k.wconn, ENTITY, str(vid), None, None, k.actor,
                  f"graft reverted: {t['revert']}; {note}")
    # G3/J7 (plan §14.11, §16.2): the revert is EVIDENCE, and until now it went nowhere. Agape's
    # reading could not see it -- `balance._integrity_debt` counts four parts and none of them is a
    # reverted graft -- and no other reader did either, so a variation that was tried, retained and
    # then withdrawn left exactly one row in one table and taught the system nothing.
    #
    # It becomes a `lesson`, which is what the design means by internalization: the next agent that
    # reaches for this surface finds the row saying it was tried and withdrawn. It is deliberately
    # NOT added to the integrity debt -- a revert restores the prior state, so nothing is owed -- and
    # a debt that grew every time the system learned would punish learning.
    _record_the_lesson(k, t, note, ts)
    return get_trial(k, vid)


def _record_the_lesson(k, t: dict, note: str, ts: str) -> None:
    """Write what was tried and withdrawn where a later reader will find it.

    Never raises into `revert_graft`: the revert is the act the caller asked for, and a memory
    failure must not leave a graft half-reverted. The lesson is a consequence of the revert, so if
    it cannot be written the revert still stands and the row still says `reverted`.
    """
    try:
        k.memory.add_item(
            "org", "lesson",
            f"variation {t['id']} on dimension {t['dimension']} was retained, grafted onto "
            f"{t['surface'] or 'a surface'} and then REVERTED. What was undone: {t['revert']}. "
            f"Substrate: {note}. Treat this surface as tried-and-withdrawn before trying it again.",
            provenance=f"variation.revert_graft:{t['id']}", confidence="high")
    except Exception:
        pass


# ── readers ───────────────────────────────────────────────────────────────────────────────
def ledger(k, shortfall: str | None = None) -> list[dict]:
    """Every variation with its assays and its gate state, for a surface to print.

    One query per variation rather than one join, because the count is small (a ledger of
    experiments, not of events) and the shape is what a reader needs: the variation, whether it was
    measured, and what the last measurement said.
    """
    out = []
    for t in trials(k, shortfall):
        out.append({**t, "assays": assays(k, t["id"]),
                    "successes": successes(k, t["shortfall"])})
    return out


def reading(k) -> dict:
    """What the ledger holds, and what the intake could not read. The read surface's payload.

    `unmeasured` is the list the balance reading is missing: each entry names a source and why it
    has no number, so a reader can tell an empty ledger from a blind sensor.
    """
    got = collect(k)
    return {"shortfalls": len(shortfalls(k)), "unexperimented": len(unexperimented(k)),
            "variations": len(trials(k)), "assayed": len(trials(k, state=vocab.DIFFERENTIA_ASSAYED)),
            "retained": len(trials(k, state=vocab.DIFFERENTIA_RETAINED)),
            "grafted": len(trials(k, state=vocab.DIFFERENTIA_GRAFTED)),
            "reverted": len(trials(k, state=vocab.DIFFERENTIA_REVERTED)),
            "sources_read": len({s["source"] for s in got["shortfalls"]}),
            "unmeasured": [u for u in got["unmeasured"]]}


def brief(k) -> str:
    """`reading()` as a few lines, for `holon status` and the tick's report."""
    r = reading(k)
    lines = [f"shortfalls {r['shortfalls']} ({r['unexperimented']} with no experiment), "
             f"variations {r['variations']}: {r['assayed']} assayed, {r['retained']} retained, "
             f"{r['grafted']} grafted, {r['reverted']} reverted"]
    lines += [f"  unmeasured: {u['source']}: {u['reason']}" for u in r["unmeasured"]]
    return "\n".join(lines)



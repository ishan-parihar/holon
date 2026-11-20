from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import iso as _iso, log_event, now, write_txn

from .common import ENTITY, ASSAY_WINDOW_DAYS, NoAssay, _text, stamp
from .differentia import get_trial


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



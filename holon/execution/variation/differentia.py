from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import iso as _iso, log_event, now, write_txn

from .common import ENTITY, _text, stamp
from .intake import get_shortfall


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



"""The balance reading: four measures of what the two drives actually did (2026-11-18 §4.1).

**The rule these four imply, stated here and gated nowhere.** Shift the shared `[budget]` toward
repair in proportion to **integrity debt**, and toward exploration in proportion to **exploration
debt** -- while both floors stay non-zero. The floors already exist and are not duplicated here:
`[memory] novelty_slots` reserves an exploration floor inside the steering portfolio
(`capabilities/context.py:_steering_portfolio`, which takes that many never-surfaced items before
the incumbents), and `[context] recall_floor_chars` reserves the recall floor that
`compile_context` computes as `other_allowance` before any other section renders. Tension is the
simultaneous presence of those two floors; the two debts move the discretionary middle between
them. Nothing here moves it. This is a **report**: it returns data, and no caller acts on it.

**Why it is not a gate.** A balance reading that opened an incident or changed an exit code before
it has been observed for a period would go red for reasons that have nothing to do with drift, and
the reader learns to skim it (2026-11-18 §5, item 2). The no-gate property is structural rather
than promised: this module opens no connection, issues no statement that writes, and calls no
mutator. `tests/test_balance.py` asserts all three, and asserts that `Kernel.triggers()` names no
balance loop and that `holon status` still exits 0 under the heaviest repair load a test can build.

**Why a measure reports `null`.** A measure whose source does not exist yet is reported as
`state="unmeasured"` with the reason, never as a zero. A fabricated 0 is the one outcome that
makes this reading worse than nothing: it is indistinguishable from health, and it is exactly the
substitution the immune system's own review window makes today, where `[memory] review_days = 0`
means nothing sets `review_by` and "0 items past review" measures an off switch rather than a clean
corpus. Each measure's `value` adds only the parts that could be measured, so it is a **lower
bound**, and `unmeasured` names what it could not count -- which also says which way the error
points.

Sources, all of them already written by someone else (law 3 -- this module reads `work.db` and
`memory.db` through the kernel's own connections and writes neither):

  repair load        work.db `tasks` (open incidents, invariant-breach incidents, backlog age),
                     `guards` (registered, and registered-but-dead), and `metrics()`
  integrity debt     memory.db `items.review_by`, work.db `outputs.verified`, and two classes
                     with no registry at all (below)
  exploration rate   work.db `tasks` (`playbook-refinement`), memory.db `usage_log` (an item's
                     first surfacing), memory.db `items` (`provenance LIKE 'promoted:%'`)
  exploration debt   `metrics()` `repeat_count`, `outputs.body` proposals, and one join that has
                     no ledger to join against (below)

No new database, no new table and no new config key: the window is a parameter whose default is
`metrics()`'s own thirty days.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Callable

from holon.core import vocab
from holon.core.db import iso as _iso

# The live work statuses, derived rather than restated (law 5). `Kernel._incident_open` spells the
# same four out by hand; this is the set a reader means by "still owed".
LIVE_WORK_STATUSES = tuple(s for s in vocab.WORK_STATUSES if s not in vocab.TERMINAL)

# `_invariant_triggers` mints one incident per violated bound invariant, titled
# `Incident: invariant <record> violated`. The prefix is the loop's own, so the count reads the
# incidents it wrote rather than re-deriving a breach from the records.
INVARIANT_INCIDENT_PREFIX = "Incident: invariant "
INVARIANT_INCIDENT_SUFFIX = " violated"

# `_playbook_refinements` files one work per refinement and per first playbook, with this class.
# It is the only loop the kernel runs that VARIES something, so it is the only variation the
# kernel can count (2026-11-18 F2: Branch E is one loop that varies existing playbooks).
VARIATION_CLASS = "playbook-refinement"

# A promotion is an item `Memory.promote_recurring` lifted to a wider scope: its provenance names
# the sources it was derived from. Nothing records the promotion as an event, so the provenance
# prefix is the only ledger there is.
PROMOTED_PREFIX = "promoted:%"

DEFAULT_DAYS = 30

_INDICATOR = "—"


class _NoSource:
    """A measure with no source: reported with its reason, never as a fabricated zero."""

    def __init__(self, reason: str):
        self.reason = reason


def _unmeasured(reason: str) -> dict:
    return {"state": vocab.MEASURE_STATES[1], "value": None, "reason": reason}


def _measured(value: Any, n: int | None = None, reason: str | None = None) -> dict:
    """A measured part. `value=None` with `n=0` is `metrics()`'s own "no sample yet" convention,
    and it says so, because a rate with no cohort is not a zero."""
    out: dict = {"state": vocab.MEASURE_STATES[0], "value": value}
    if n is not None:
        out["n"] = n
    if reason:
        out["reason"] = reason
    return out


def _part(reader: Callable[[], Any]) -> dict:
    """Run one reader and shape its result.

    A reader may return a number (a measured part), a `_NoSource` (unmeasured, with the reason it
    gave), or a part it shaped itself (a rate, or a special case). A raise becomes an unmeasured
    part with the exception's own words: one unreadable source must cost its own measure and
    nothing else, and the surface that prints this must never be the thing that fails.
    """
    try:
        got = reader()
    except Exception as e:                      # a source going away is a reading, not an outage
        return _unmeasured(f"the source could not be read: {type(e).__name__}: {e}")
    if isinstance(got, dict):
        return got
    if isinstance(got, _NoSource):
        return _unmeasured(got.reason)
    return _measured(got)


def _measure(drive: str, value: Any, parts: dict, basis: str) -> dict:
    """One measure: its drive, its headline, the parts it is made of, and what it could not count.

    `value=None` means no part could be measured at all -- the whole measure is unmeasured. A
    number means at least one part was measured, and then `unmeasured` is the list a reader needs
    to know the number is a lower bound rather than a total.
    """
    unmeasured = sorted(name for name, p in parts.items() if p["state"] != vocab.MEASURE_STATES[0])
    if value is None:
        return {"drive": drive, "state": vocab.MEASURE_STATES[1], "value": None,
                "basis": basis, "parts": parts, "unmeasured": unmeasured,
                "reason": "no part of this measure could be read: " + ", ".join(unmeasured)}
    return {"drive": drive, "state": vocab.MEASURE_STATES[0], "value": value,
            "basis": basis, "parts": parts, "unmeasured": unmeasured}


def _sum(parts: dict, names: tuple[str, ...]) -> int | None:
    """The count parts a measure adds up. A rate or an age is never in `names`.

    A part with no sample (`value=None`, `n=0`) is SKIPPED rather than fatal: it is a rate's
    convention, and refusing to add the parts that DO have a number would throw away a real reading
    because an unrelated ratio had no cohort.
    """
    values = [parts[n]["value"] for n in names
              if parts[n]["state"] == vocab.MEASURE_STATES[0] and parts[n]["value"] is not None]
    return sum(values) if values else None


# ── repair load ──────────────────────────────────────────────────────────
def _open_incidents(k) -> int:
    marks = ",".join("?" * len(LIVE_WORK_STATUSES))
    return k.wconn.execute(
        f"SELECT count(*) FROM tasks WHERE stage IS NULL AND task_class='incident' "
        f"AND status IN ({marks})", LIVE_WORK_STATUSES).fetchone()[0]


def _invariant_breaches(k) -> int:
    marks = ",".join("?" * len(LIVE_WORK_STATUSES))
    return k.wconn.execute(
        f"SELECT count(*) FROM tasks WHERE stage IS NULL AND task_class='incident' "
        f"AND status IN ({marks}) AND title LIKE ?",
        (*LIVE_WORK_STATUSES, INVARIANT_INCIDENT_PREFIX + "%" + INVARIANT_INCIDENT_SUFFIX)).fetchone()[0]


def _guard_parts(k) -> tuple[dict, dict]:
    """Registered guards, and the ones whose `[checks.class]` no longer resolves.

    This is the only guard FAILURE the data can prove. A guard's last run is stored nowhere: 0012
    gives the table a `check` reference and no status column, so `_guard_triggers` runs the command
    and its verdict lives in the incident it mints -- which is already counted in
    `open_incidents`. A live failure count here would be an invention; `guards_dead` is the state
    the configuration itself can be read to prove.
    """
    try:
        rows = k.wconn.execute('SELECT name, "check" FROM guards').fetchall()
        classes = (k.config.get("checks") or {}).get("class") or {}
        dead = [r["name"] for r in rows if not (classes.get(r["check"]) or {}).get("commands")]
    except Exception as e:
        why = f"the guards table could not be read: {type(e).__name__}: {e}"
        return _unmeasured(why), _unmeasured(why)
    return _measured(len(rows)), _measured(len(dead))


def _metric_part(m, pick: Callable[[dict], dict]) -> dict:
    """A number `metrics()` already computes, with the sample size it computed it over.

    A rate without its `n` is a number nobody can bound -- `_metric_brief`'s own rule, and the
    reason this reads the cell rather than re-deriving the query: one query, one definition.
    """
    if not isinstance(m, dict):
        return _unmeasured("`metrics()` could not be read for this window, so the number the "
                           "kernel already computes is unavailable to this reading")
    try:
        cell = pick(m)
    except Exception as e:
        return _unmeasured(f"`metrics()` did not carry this number: {type(e).__name__}: {e}")
    return _measured(cell.get("value"), n=cell.get("n"))


def _repair_load(k, m) -> dict:
    registered, dead = _guard_parts(k)
    parts = {
        "open_incidents": _part(lambda: _open_incidents(k)),
        "invariant_breaches": _part(lambda: _invariant_breaches(k)),
        "guards_registered": registered,
        "guards_dead": dead,
        "rework_rate": _metric_part(m, lambda d: d["rework_rate"]),
        "backlog_age_h": _metric_part(m, lambda d: {"value": d["backlog"]["oldest_age_h"],
                                                    "n": d["backlog"]["ready_stages"]}),
    }
    # The other four are lenses, not additional work: a violating invariant and a dead guard each
    # KEEP an incident, so adding them to the headline would count the same repair twice, and a
    # rate and an age are not counts at all.
    basis = ("`value` is the queue the integrity drive owes: open incidents. The other parts are "
             "lenses on that queue and on the work clogging it -- a violated invariant and a "
             "guard failure each keep an incident, so adding them would count the same repair twice")
    return _measure(vocab.BALANCE_DRIVE_OF[vocab.BALANCE_MEASURES[0]],
                    parts["open_incidents"]["value"], parts, basis)


# ── integrity debt ───────────────────────────────────────────────────────
def _items_past_review(k) -> Any:
    """Live items whose `review_by` has passed.

    The off switch is the whole point. `[memory] review_days` defaults to 0, and then
    `Memory._review_by` writes nothing: "0 items past review" would measure an unset ceiling and
    read as a clean corpus. So a zero with the writer off is reported as UNMEASURED, with the
    reason -- and a zero with the writer ON is a real zero, reported as one.
    """
    cutoff = _iso(datetime.now(timezone.utc))
    n = k.mconn.execute(
        "SELECT count(*) FROM items WHERE superseded_by IS NULL AND review_by IS NOT NULL "
        "AND review_by < ?", (cutoff,)).fetchone()[0]
    if n:
        return n
    # The capability's own window, not the config file's: `Memory._review_by` reads this field, so
    # this is the value that decides whether anything can be past review at all.
    window = int(getattr(k.memory, "review_window_days", 0) or 0)
    if window > 0:
        return 0
    return _NoSource(f"the memory review window is {window} (the default: `[memory] review_days = 0` "
                     f"is OFF): nothing sets `review_by`, so 0 items past review measures an off "
                     f"switch, not a clean corpus")


def _unverified_results(k, since: str) -> int:
    """Execute results a verifier never judged.

    The script lane is excluded because its `verified` stays NULL by construction -- a token-less
    lane never wakes a verifier, and counting it would report every automated job as debt
    (`metrics()` says the same thing about its own denominator).
    """
    return k.wconn.execute(
        "SELECT count(*) FROM outputs o JOIN tasks t ON t.id = o.task_id "
        "WHERE o.kind='execute' AND t.stage='execute' AND t.status='done' AND o.verified IS NULL "
        "AND t.lane <> 'script' AND t.created_at > ?", (since,)).fetchone()[0]


def _integrity_debt(k, since: str) -> dict:
    parts = {
        "items_past_review": _part(lambda: _items_past_review(k)),
        "unverified_results": _part(lambda: _unverified_results(k, since)),
        # Both of these WERE unmeasured because the registry they need did not exist. It does now:
        # the Record Manifest (0033) declares `expiry` per artifact class and `fitness` per class,
        # with Branch I writing the first and Branch E the second. A reason that still says "not
        # built" would be a false statement in the tree, which is the same class of defect as a
        # fabricated number -- so these read the manifest and only fall back to a reason if the
        # table is not there (an instance that has not migrated).
        "artifact_classes_without_expiry": _part(lambda: _manifest_part(
            k, "expiry", "no `record_manifest` table on this instance: it has not been migrated, "
                         "so no artifact class declares a retention condition")),
        "capabilities_without_fitness": _part(lambda: _manifest_part(
            k, "fitness", "no `record_manifest` table on this instance: it has not been migrated, "
                          "so no artifact class declares fitness evidence")),
    }
    basis = ("`value` adds the parts that could be counted -- rows integrity has not cleaned. "
             "An unmeasured part makes it a LOWER bound, and `unmeasured` names which, so the "
             "reader knows the number is short rather than complete")
    return _measure(vocab.BALANCE_DRIVE_OF[vocab.BALANCE_MEASURES[1]],
                    _sum(parts, ("items_past_review", "unverified_results",
                                 "artifact_classes_without_expiry", "capabilities_without_fitness")),
                    parts, basis)


# ── exploration rate ─────────────────────────────────────────────────────
def _manifest_part(k, field: str, why: str) -> dict:
    """A Record Manifest count, or the reason the manifest is not there.

    `field` is one of Branch E's `fitness` or Branch I's `expiry`: the count is the classes that
    declare NEITHER, which is the accretion the manifest exists to make visible. The registry is
    read through the kernel's own connection and nothing is written -- this is a reading, not a gate
    (the gate is `lint`'s manifest pack, and the retention gate is `variation.retain`).
    """
    try:
        blank = k.wconn.execute(
            "SELECT count(*) FROM record_manifest WHERE coalesce(?, '') = '' "
            "AND coalesce(?, '') = ''", (field, field)).fetchone()[0]
        declared = k.wconn.execute("SELECT count(*) FROM record_manifest").fetchone()[0]
    except Exception:
        return _NoSource(why)
    return _measured(blank, n=declared, reason=None) if declared else _measured(None, n=0, reason=(
        "the Record Manifest is empty: nothing has been declared, so nothing is in arrears"))


def _variations_opened(k, since: str) -> int:
    """Variations opened in the window, from the Differentia (0034).

    It used to count `task_class='playbook-refinement'` works, because that was the only loop that
    VARIES something and therefore the only variation the kernel could count (2026-11-18 F2: "Branch
    E is one loop that varies existing playbooks"). The ledger records variations as variations now,
    so the count is of experiments rather than of one loop's work -- and the two are not the same
    number, which is the point of having a ledger.
    """
    return k.wconn.execute(
        "SELECT count(*) FROM differentia WHERE created_at > ?", (since,)).fetchone()[0]


def _novel_items_surfaced(k, since: str) -> Any:
    """Items whose FIRST surfacing fell in the window.

    `usage_log` is the item→reader edge 0007 exists for ("is the novelty slot finding anything"),
    and an item's first row is precisely its novelty surfacing: before it, `uses` was zero and the
    item was in `never_used`, the group `_steering_portfolio` reserves `novelty_slots` for.
    """
    if not getattr(k.memory, "usage_log", False):
        return _NoSource("this memory.db predates migration 0007, so `usage_log` does not exist "
                         "and no item's first surfacing is recorded")
    return k.mconn.execute(
        "SELECT count(*) FROM (SELECT item_id, min(ts) AS first_ts FROM usage_log GROUP BY item_id) "
        "WHERE first_ts > ? AND first_ts <= ?",
        (since, _iso(datetime.now(timezone.utc)))).fetchone()[0]


def _promotions(k, days: int) -> dict:
    """Of the items promoted at least `days` ago, the share still live.

    "Survived" is measured from what exists: a promoted item that nothing has superseded is still
    standing, and `valid_from` dates the cohort. With no cohort there is no rate -- that is
    `metrics()`'s "no sample yet", not a zero.
    """
    cutoff = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    n, live = k.mconn.execute(
        "SELECT count(*), sum(superseded_by IS NULL) FROM items "
        "WHERE provenance LIKE ? AND valid_from < ?", (PROMOTED_PREFIX, cutoff)).fetchone()
    if not n:
        return _measured(None, n=0,
                         reason=f"no cohort: nothing was promoted {days} days ago, so there is no "
                                f"survival rate to report yet")
    return _measured(round((live or 0) / n, 3), n=n)


def _exploration_rate(k, since: str) -> dict:
    parts = {
        # ONE row, and it is this one. There used to be a second part over the same function called
        # `experiments_opened`, left behind when the count moved from playbook-refinement works to the
        # ledger (0034). Both parts held the same number and the measure ADDED them, so a ledger with
        # one variation read as two. Two names for one function is the whole defect; the fix is to
        # have one name.
        "variations_opened": _part(lambda: _variations_opened(k, since)),
        # 2026-11-18 §4.4 is built: `differentia` (0034) records each variation with the dimension
        # it opens, the surface it will add and the experiment work that ran it. Before it, "how
        # many experiments were opened" had no table to count and this part said so.
        "novel_items_surfaced": _part(lambda: _novel_items_surfaced(k, since)),
        "promotions_survived_1m": _part(lambda: _promotions(k, 30)),
        "promotions_survived_3m": _part(lambda: _promotions(k, 90)),
    }
    basis = ("`value` is the count of variation acts in the window: refinements opened plus items "
             "surfaced for the first time. The two promotion parts are RATES -- how much of what "
             "was retained is still standing -- and are printed beside the count, never added to it")
    return _measure(vocab.BALANCE_DRIVE_OF[vocab.BALANCE_MEASURES[2]],
                    _sum(parts, ("variations_opened", "novel_items_surfaced")),
                    parts, basis)


# ── exploration debt ─────────────────────────────────────────────────────
def _proposals_surfaced(k, since: str) -> int:
    """Execute results that carried improvement proposals -- the shortfall stream as written.

    A proposal is the contract's own field (`contract.py`: "improvements, routed to the steward"),
    so this counts shortfalls the organization STATED, not ones a reader inferred. Rows are parsed
    in Python rather than with `json_extract` because one JSON function in one SQL statement is a
    dependency on the SQLite build, and a window of execute outputs is small.
    """
    n = 0
    for (body,) in k.wconn.execute(
            "SELECT o.body FROM outputs o JOIN tasks t ON t.id = o.task_id "
            "WHERE o.kind='execute' AND t.created_at > ?", (since,)).fetchall():
        try:
            parsed = json.loads(body or "{}")
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict) and parsed.get("proposals"):
            n += 1
    return n


def _repeat_part(m) -> dict:
    """`metrics()['repeat_count']`, with the class it names.

    The class is the actionable half: `[metrics] repeat_count_max` bounds a KIND of job, so a count
    without its class tells the reader that something is repetitive and not what to automate.
    """
    base = _metric_part(m, lambda d: d["repeat_count"])
    if base["state"] != vocab.MEASURE_STATES[0] or not isinstance(m, dict):
        return base
    out = dict(base)
    out["task_class"] = (m.get("repeat_count") or {}).get("task_class")
    return out


def _exploration_debt(k, since: str, m) -> dict:
    parts = {
        "repeat_count": _repeat_part(m),
        "proposals_surfaced": _part(lambda: _proposals_surfaced(k, since)),
        # The join the reason used to say did not exist: `shortfalls` (stated, deduped, counted)
        # LEFT JOIN `differentia` (tried). A shortfall with no variation against it is exploration
        # debt, and the direction of the old error was toward MORE of it.
        "shortfalls_without_experiment": _part(lambda: _measured(
            k.wconn.execute("SELECT count(*) FROM shortfalls s WHERE NOT EXISTS "
                            "(SELECT 1 FROM differentia d WHERE d.shortfall = s.key)").fetchone()[0])),
    }
    basis = ("`value` adds the two counts: repetitions of the single most frequent body-waking "
             "kind of job -- the kernel's own signal that a manual job has become a command "
             "(`[metrics] repeat_count_max`) -- and the proposals the organization stated. An "
             "unmeasured part makes it a lower bound, and the direction of the error is toward "
             "MORE exploration debt, not less")
    return _measure(vocab.BALANCE_DRIVE_OF[vocab.BALANCE_MEASURES[3]],
                    _sum(parts, ("repeat_count", "proposals_surfaced",
                                 "shortfalls_without_experiment")),
                    parts, basis)


# ── the split the four imply ─────────────────────────────────────────────
def _floors(k) -> dict:
    """The two floors that already exist. Named, not re-implemented (2026-11-18 §4.1)."""
    ctx = k.config.get("context") or {}
    budget = int(ctx.get("budget_chars", 0) or 0)
    recall = int(ctx.get("recall_floor_chars", 0) or 0)
    mem = k.config.get("memory") or {}
    return {
        "repair": {
            "recall_floor_chars": recall,
            "budget_chars": budget,
            # compile_context: floor = min(recall_floor, budget // 3); other_allowance = budget -
            # max(keep_total, floor). The reservation is what makes the recall floor real.
            "reserved_chars": min(recall, budget // 3),
            "source": "[context] recall_floor_chars, reserved by capabilities/context.py as "
                      "`other_allowance` before any other section renders",
        },
        "exploration": {
            "novelty_slots": int(mem.get("novelty_slots", 0) or 0),
            "steering_slots": int(mem.get("steering_slots", 0) or 0),
            "source": "[memory] novelty_slots, taken by capabilities/context.py "
                      "`_steering_portfolio` before the incumbents",
        },
    }


def _split(k, measures: dict) -> dict:
    """The direction the four measures imply, and the floors it must not violate.

    A ratio, not a limit. The share is the integrity share of the discretionary middle: above a
    half and the middle moves toward repair, below it toward exploration, and neither floor is
    available to move -- `floors` names both so the reader can see what the shift may not touch.

    The share is a DIRECTION, not a quantity. The two debts are counted in different units (rows
    of unreviewed memory and unverified results, against repetitions of one job and stated
    proposals), and each is a lower bound over different parts. What the number is good for is
    which way to move; what it is not good for is how far.
    """
    floors = _floors(k)
    integ = measures[vocab.BALANCE_MEASURES[1]]
    extr = measures[vocab.BALANCE_MEASURES[3]]
    out: dict = {"toward": None, "repair_share": None, "floors": floors,
                 vocab.BALANCE_MEASURES[1]: integ["value"],
                 vocab.BALANCE_MEASURES[3]: extr["value"],
                 "basis": "shift the shared budget toward repair in proportion to integrity debt, "
                          "and toward exploration in proportion to exploration debt; both floors "
                          "stay non-zero, so only the discretionary middle moves"}
    if integ["value"] is None or extr["value"] is None:
        out["reason"] = ("one of the two debts has no measured part, so a ratio would be a "
                         "fabricated number: " +
                         ", ".join(sorted(set(
                             [f"{vocab.BALANCE_MEASURES[1]}:{n}" for n in integ["unmeasured"]] +
                             [f"{vocab.BALANCE_MEASURES[3]}:{n}" for n in extr["unmeasured"]]))))
        return out
    total = integ["value"] + extr["value"]
    if total <= 0:
        out["reason"] = ("both debts read zero: with nothing owed on either side there is no "
                         "proportion to state, and the reading says so rather than inventing 0.5")
        return out
    share = round(integ["value"] / total, 3)
    out["repair_share"] = share
    out["toward"] = ("repair" if share > 0.5 else ("exploration" if share < 0.5 else "even"))
    return out


# ── the reading ──────────────────────────────────────────────────────────
# J1: the arbiter's rule, as a predicate. The reading has always computed the four measures and the
# direction they imply; nothing has ever read the result to decide anything. This is the first
# decider, and it is deliberately the smallest one that can be wrong safely: it answers a yes/no
# question about ONE act (may an evolution open?) and returns its reason either way.
#
# It is a floor, not a ceiling. The standing ruling withdrew every plasticity budget and forbids
# putting one back, so this refuses nothing that the exploration floor already permits: if
# `novelty_slots` is non-zero, exploration has a reserved allowance and a trial may open. What it
# refuses is the case where the integrity side owes something that must be paid first AND the
# exploration floor is empty -- which is the same condition the steering portfolio already enforces
# for memory, stated once for the drives.
def allow_variation(r: dict) -> tuple[bool, str]:
    """May an evolution open, given this reading? `(allowed, reason)` -- never raises.

    The reason is part of the return value rather than a log line, because a refusal nobody can
    read is the same defect as a gate nobody calls: `open_trial` hands it to the caller.
    """
    try:
        debt = r["measures"][vocab.BALANCE_MEASURES[1]]
        owed = debt.get("value")
        # THE PRODUCER NESTS, SO THE READER DESCENDS. `_floors` puts the exploration allowance
        # under `floors["exploration"]["novelty_slots"]`; this read the FLAT
        # `floors["novelty_slots"]`, which is always `None`, so `slots` was always 0. Measured on a
        # scratch kernel: the reading reported 2 and the arbiter answered "novelty_slots 0" -- the
        # right answer for the wrong reason, and with integrity debt non-zero the same reading
        # REFUSED, which `open_trial` turns into `PermissionError`, so no variation could ever open
        # on an instance that owed anything. The guard that should have caught it hand-built the
        # flat shape on both sides of the seam.
        floors = ((r.get("split") or {}).get("floors") or {}).get("exploration") or {}
        slots = int(floors.get("novelty_slots") or 0)
        if owed is None:
            return True, "integrity debt is unmeasured, so there is nothing to pay first"
        if owed > 0 and slots <= 0:
            return False, (f"integrity debt is {owed} and the exploration floor is empty "
                           f"(novelty_slots=0): pay the debt before opening a variation")
        return True, (f"integrity debt {owed}, novelty_slots {slots}: the floor holds")
    except (KeyError, TypeError, ValueError) as e:
        # A reading that cannot be read must not block the drive it is meant to weigh. The caller
        # gets the truth -- that the arbiter could not answer -- rather than a refusal it cannot
        # act on.
        return True, f"the reading could not be read ({type(e).__name__}: {e}); not refused"


_MEASURES = (
    (vocab.BALANCE_MEASURES[0], lambda k, since, m: _repair_load(k, m)),
    (vocab.BALANCE_MEASURES[1], lambda k, since, m: _integrity_debt(k, since)),
    (vocab.BALANCE_MEASURES[2], lambda k, since, m: _exploration_rate(k, since)),
    (vocab.BALANCE_MEASURES[3], lambda k, since, m: _exploration_debt(k, since, m)),
)


def reading(k, days: int = DEFAULT_DAYS) -> dict:
    """The four measures, and the split they imply. Reads only; returns data.

    Never raises: a measure whose source is missing, empty or broken reports itself unmeasured
    with the reason, and the other three are unaffected. A caller that prints this must not have
    to know that.
    """
    since = _iso(datetime.now(timezone.utc) - timedelta(days=days))
    try:
        m = k.metrics(days=days)
    except Exception as e:                      # metrics() is one source among several
        m = _NoSource(f"`metrics()` raised {type(e).__name__}: {e}")
    measures: dict[str, dict] = {}
    for name, reader in _MEASURES:
        try:
            measures[name] = reader(k, since, m)
        except Exception as e:                  # a measure that cannot be built is still reported
            measures[name] = {
                "drive": vocab.BALANCE_DRIVE_OF[name], "state": vocab.MEASURE_STATES[1],
                "value": None, "basis": "this measure could not be computed at all",
                "parts": {}, "unmeasured": [],
                "reason": f"the measure raised {type(e).__name__}: {e}"}
    try:
        split = _split(k, measures)
    except Exception as e:
        split = {"toward": None, "repair_share": None, "floors": {},
                 "reason": f"the split could not be computed: {type(e).__name__}: {e}"}
    return {"days": days, "since": since, "measures": measures, "split": split}


def brief(r: dict) -> str:
    """The reading as three lines for a surface that has no room for four paragraphs.

    A measure built from only some of its parts is marked `(partial)`, because a bare number there
    reads as a clean corpus -- which is the one misreading this whole mechanism exists to prevent.
    """
    short = []
    for name in vocab.BALANCE_MEASURES:
        m = r["measures"][name]
        value = m["value"]
        shown = (f"{value:.4g}" if isinstance(value, float) else str(value)) if value is not None \
            else "unmeasured"
        if value is not None and m["unmeasured"]:
            shown += " (partial)"
        short.append(f"{name.replace('_', ' ')} {shown}")
    split = r["split"]
    if split.get("repair_share") is None:
        middle = f"split unavailable ({_short(split.get('reason') or 'no reason recorded', 64)})"
    else:
        middle = (f"split: toward {split['toward']} "
                  f"({split['repair_share']:.2f} of the discretionary middle)")
    floors = split.get("floors") or {}
    repair = floors.get("repair") or {}
    exploration = floors.get("exploration") or {}
    floor_text = (f"floors: novelty_slots={exploration.get('novelty_slots', _INDICATOR)}, "
                  f"recall_floor={repair.get('reserved_chars', _INDICATOR)}/"
                  f"{repair.get('budget_chars', _INDICATOR)} chars")
    lines = ["drives: " + " · ".join(short), f"        {middle} · {floor_text}"]
    gaps = [f"{name}({', '.join(r['measures'][name]['unmeasured'])})"
            for name in vocab.BALANCE_MEASURES if r["measures"][name]["unmeasured"]]
    if gaps:
        lines.append("        unmeasured: " + ", ".join(gaps))
    return "\n".join(lines)


def _short(text: str, limit: int) -> str:
    """A reason cut to what a status line can hold, on a word boundary where one is near."""
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    cut = text[:limit]
    space = cut.rfind(" ")
    return (cut[:space] if space > limit // 2 else cut) + "…"
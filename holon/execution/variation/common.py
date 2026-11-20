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



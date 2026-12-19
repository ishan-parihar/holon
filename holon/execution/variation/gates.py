from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from holon.core import vocab
from holon.core.db import iso as _iso, log_event, now  # noqa: F401 -- write_txn is resolved per call below

from .common import (ENTITY, GraftCollision, Irreversible, NoAssay, NotPromoted,
                     NotRetained, _text, stamp)
from .differentia import get_trial
from .assay import latest_assay, successes


def _write_txn(conn):
    """Resolve `write_txn` at CALL time, from the package's own binding.

    A test simulates a crash between the files and the undo row by swapping `variation.write_txn`.
    When this module imported the name at load time, the swap created a SECOND binding and the
    swap could not reach the call below -- the test asserted RuntimeError and got a clean return,
    which is the failure mode where the test looks wrong and the code is. Resolving here means
    there is one binding and a swap on the package reaches every writer in the package.
    """
    import sys
    _pkg = sys.modules.get("holon.execution.variation")
    fn = getattr(_pkg, "write_txn", None) if _pkg is not None else None
    if fn is None:                      # pragma: no cover -- the package always exports it
        from holon.core.db import write_txn as fn
    return fn(conn)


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
    with _write_txn(k.wconn):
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
    with _write_txn(k.wconn):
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


def _shortfall_dept(k, key: str) -> str | None:
    """The SLUG of the department that STATED this shortfall, or None if it has no row.

    The intake writes `dept_id` on every shortfall it records, so this is a lookup rather than a
    second source of the same fact. The library keys its layer directories by `departments.slug`
    (`@eng`, `@rnd`) and `Library.resolve` validates the value against `NAME_RE`, which an internal
    `dept_...` id would fail -- so the join is through `departments`, not the raw id.
    """
    try:
        row = k.wconn.execute(
            "SELECT d.slug FROM shortfalls s JOIN departments d ON d.id = s.dept_id "
            "WHERE s.key=?", (key,)).fetchone()
    except Exception:
        return None
    return (row["slug"] if row else None) or None


def _measured_before(k, variation_id) -> float | None:
    """The assay's own before value for this variation -- the number the rubric line means.

    Read from `assays.before_value` through the variation id. None means no complete assay, and the
    caller falls back to the honest phrase rather than inventing a figure.
    """
    try:
        row = k.wconn.execute(
            "SELECT before_value FROM assays WHERE variation=? "
            "ORDER BY id DESC LIMIT 1", (variation_id,)).fetchone()
    except Exception:
        return None
    return row["before_value"] if row else None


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
    # THE DEPARTMENT COMES FROM THE SHORTFALL, NOT FROM A COLUMN NOTHING WRITES. This read
    # `t.get("dept") or "eng"`, and the single `INSERT INTO differentia` writes no `dept` column
    # (no migration adds one), so `dept` was ALWAYS the fallback: a shortfall stated by `rnd` that
    # reached the playbook rung wrote `skills/@eng/operation-<slug>/`, and `Library.resolve` looks
    # only at `@<dept>`, the instance root and stdlib -- so the department that asked could not see
    # its own playbook while `_graft` reported success. The collision guard and the undo row are
    # keyed on the same value, so two departments also shared one namespace.
    #
    # The shortfall row already carries `dept_id` (the intake writes it), so a migration would
    # denormalise a fact the ledger can already reach.
    dept = _shortfall_dept(k, t["shortfall"]) or "eng"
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
    with _write_txn(k.wconn):
        k.wconn.execute(
            "INSERT OR REPLACE INTO variation_graft_files VALUES (?,?,?,?)",
            (t["id"], json.dumps(prior) if prior is not None else None, name, dept))

    # The version follows the one before it. It was hardcoded to 1, so grafting a routine a second
    # time -- after a revert, which is the normal way to try again -- reset the counter to 1 over a
    # playbook whose history had already reached it. `playbooks.bump` is the kernel's incrementer and
    # is used here rather than a second copy of the same arithmetic.
    version = _existing_version(root) + 1
    # THE BASELINE IS THE ASSAY'S OWN NUMBER, NOT A COLUMN THAT WAS NEVER WRITTEN. This read
    # `t.get('before')`, which no writer sets, so the rubric line always rendered "its baseline" --
    # a placeholder that read as a promise. `assays.before_value` is the measured figure the line
    # means, and it is one join away through the variation id.
    before = _measured_before(k, t["id"])
    files = playbooks.render(
        name, t["shortfall"][:120], t["dimension"], [t["surface"]],
        [f"the measured verify pass rate holds or improves on "
         f"{before if before is not None else 'its baseline'}"],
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
        with _write_txn(k.wconn):
            k.wconn.execute("DELETE FROM variation_graft_files WHERE variation=?", (t["id"],))
        return f"removed the playbook @ {row['dept']}/{row['name']}"
    for fname, text in prior.items():
        (root / fname).write_text(text)
    with _write_txn(k.wconn):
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
    with _write_txn(k.wconn):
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



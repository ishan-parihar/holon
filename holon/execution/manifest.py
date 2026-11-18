"""The Record Manifest: one row per artifact CLASS, two writers, disjoint fields.

The design names one object as "the entire coupling" between the two drives (docs/design/
2026-11-18-the-two-drives-in-tandem.md §2 and §4.2):

    Two branches, one object, disjoint verbs: Branch I may set `expiry` and `supersedes`; Branch E
    may set `fitness` and add a class. Neither may edit the other's fields.

Before this module that paragraph was documentation: a grep for `manifest`, `differentia`,
`assay` and `graft` across `holon/` found nothing, and the two drives shared a database and a
budget and no edge (F1, F3). This is the object.

Three rules hold it together.

1. **Two writers, and the refusal is the mechanism.** `declare` and `set_fitness` are Branch E's
   path; `set_expiry` and `set_supersedes` are Branch I's. Every one of them calls `_guard`, which
   raises `CrossDrive` naming the field and the branch that owns it. The guard is not decoration:
   `_amend` also builds its SET clause from the intersection of the caller's values with the
   drive's OWN columns, so a foreign field could not be written even if the guard were removed --
   but then the call would silently do nothing, which is why the guard raises instead.

2. **The birth is transactional, and it is the birth that surveils.** `declare` inserts the class
   row, runs the redundancy check, and inserts Branch I's census row -- with `census_state =
   'expiry_owed'`, which is the expiry condition at birth -- in ONE `write_txn`, with the audit
   event inside it. A class therefore cannot exist without Branch I already watching it, and a
   failure anywhere in the birth leaves no half-born class. This is the sentence the design says
   makes "scale infinitely" a property rather than a hope.

3. **A class says why it is kept, or says `none`.** `fitness` is the evidence a retention claim
   must carry; `vocab.MANIFEST_FITNESS_NONE` is an explicit value meaning "no evidence yet".
   `None` is different: it means nothing was declared, and `lint`'s manifest pack fails a class
   that has neither a fitness claim nor an expiry condition. An honest `none` is sayable; a
   fabricated claim is not required.

Nothing here writes another capability's database (law 3): the two tables are the manifest's own,
created by `0033_record_manifest.sql` beside `adopted_automations` (0031), and
`holon/execution/work.py` stays the only writer of tasks, outputs and runs.
"""

from __future__ import annotations

from holon.core import vocab
from holon.core.db import log_event, now, write_txn

# The audit trail's entity name for a manifest event.
ENTITY = "manifest"

_SELECT = ("SELECT m.class, m.carrier, m.owner, m.consumer, m.surface, m.fitness, m.supersedes, "
           "m.expiry, m.created_at, m.updated_at, s.censused_at, s.census_state, s.redundancy_at, "
           "s.redundancy_of FROM record_manifest m "
           "LEFT JOIN manifest_surveillance s ON s.class = m.class")


class CrossDrive(ValueError):
    """One branch reached for the other branch's field.

    Raised by every writer, naming the field and the branch that owns it. `ValueError`'s
    readability is deliberate: this is a caller error, not a broken instance.
    """


def _owner(name: str) -> str:
    """The branch that may write `name`, for the refusal's message."""
    if name in vocab.MANIFEST_BIRTH_FIELDS:
        return f"{vocab.MANIFEST_EVOLUTION} (at birth)"
    return vocab.MANIFEST_DRIVE_OF_FIELD.get(name, "neither branch")


def _guard(drive: str, fields) -> None:
    """Refuse any field this drive does not own. The whole coupling is this function.

    `fields` is the mapping a writer was handed, so the check is made against what the CALLER
    asked for rather than against what the SQL would accept -- a caller who names `expiry` on the
    evolution path is refused even though the column exists and the UPDATE would have taken it.
    """
    if drive not in vocab.MANIFEST_DRIVES:
        raise ValueError(f"unknown manifest drive {drive!r}; vocab.MANIFEST_DRIVES says "
                         f"{vocab.MANIFEST_DRIVES}")
    mine = set(vocab.MANIFEST_DRIVE_FIELDS[drive])
    if drive == vocab.MANIFEST_EVOLUTION:
        mine |= set(vocab.MANIFEST_BIRTH_FIELDS)
    for name in sorted(fields):
        if name not in vocab.MANIFEST_FIELDS:
            raise ValueError(f"{name!r} is not a manifest field; vocab.MANIFEST_FIELDS says "
                             f"{vocab.MANIFEST_FIELDS}")
        if name not in mine:
            raise CrossDrive(f"branch {drive} may not write {name!r}: it belongs to branch "
                             f"{_owner(name)} (docs/design/2026-11-18-the-two-drives-in-tandem.md "
                             f"§4.2)")


def _text(value) -> str:
    return "" if value is None else str(value).strip()


# ── Branch E: add a class, set its fitness ────────────────────────────────────────────────
def declare(k, cls: str, **fields) -> dict:
    """Branch E's move: add a class, and with it Branch I's surveillance.

    The four descriptive fields are required and non-empty -- a class whose carrier or consumer is
    blank cannot be found by the redundancy check or by a reader. `fitness` is optional here on
    purpose: omitting it stores NULL, which is "nothing declared", and `lint` is what says so.
    Passing `fitness=vocab.MANIFEST_FITNESS_NONE` is the explicit honest answer.

    `expiry` and `supersedes` are refused: they are Branch I's, and the birth opens them rather
    than writing them (`census_state = 'expiry_owed'`).
    """
    if "class" in fields:
        raise ValueError("the class is the second positional argument; `class` is not a field to pass")
    _guard(vocab.MANIFEST_EVOLUTION, fields)
    values = {name: _text(fields.get(name)) for name in vocab.MANIFEST_BIRTH_FIELDS if name != "class"}
    blank = [name for name, value in values.items() if not value]
    if blank:
        raise ValueError(f"a class is declared with no {', '.join(sorted(blank))}: the census row, "
                         f"the redundancy check and the expiry condition all key on them")
    cls = _text(cls)
    if not cls:
        raise ValueError("a class needs a name")
    fitness = _text(fields.get("fitness")) or None
    ts = now()
    with write_txn(k.wconn):
        k.wconn.execute(
            "INSERT INTO record_manifest (class, carrier, owner, consumer, surface, fitness, "
            "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            (cls, values["carrier"], values["owner"], values["consumer"], values["surface"],
             fitness, ts, ts))
        # The redundancy check, run at birth against the rows that exist now: two classes with one
        # (carrier, consumer) are the candidate collision. Recorded, not acted on -- it is a
        # candidate generator, never a verdict (the same rule `bylaws/units.py` states for its own
        # redundancy report).
        dup = k.wconn.execute(
            "SELECT class FROM record_manifest WHERE carrier=? AND consumer=? AND class<>? LIMIT 1",
            (values["carrier"], values["consumer"], cls)).fetchone()
        k.wconn.execute(
            "INSERT INTO manifest_surveillance (class, censused_at, census_state, redundancy_at, "
            "redundancy_of) VALUES (?,?,?,?,?)",
            (cls, ts, vocab.MANIFEST_EXPIRY_OWED, ts, dup[0] if dup else None))
        log_event(k.wconn, ENTITY, cls, None, None, k.actor,
                  "class declared by evolution: census row opened, expiry condition owed")
    return get(k, cls)


def set_fitness(k, cls: str, fitness=None, **fields) -> dict:
    """Branch E's other move: the evidence a retention claim must carry, or the word `none`.

    `set_fitness(k, cls)` with no claim is refused rather than silently clearing the column: the
    honest empty is a stated `none`, and an accidental NULL is indistinguishable from a class
    nobody has looked at.
    """
    if fitness is not None:
        fields = {**fields, "fitness": fitness}
    _guard(vocab.MANIFEST_EVOLUTION, fields)
    if not fields:
        raise ValueError("set_fitness needs a claim: the evidence a retention claim must carry, or "
                         f"the explicit {vocab.MANIFEST_FITNESS_NONE!r}")
    if set(fields) != {"fitness"}:
        raise ValueError(f"set_fitness writes `fitness` and nothing else; got {sorted(fields)}")
    claim = _text(fields["fitness"])
    if not claim:
        raise ValueError("a fitness claim is a sentence of evidence or the explicit "
                         f"{vocab.MANIFEST_FITNESS_NONE!r}; it is not blank")
    return _amend(k, vocab.MANIFEST_EVOLUTION, cls, {"fitness": claim})


# ── Branch I: set the expiry, set the supersession ────────────────────────────────────────
def set_expiry(k, cls: str, expiry=None, **fields) -> dict:
    """Branch I's move: the condition under which this class is retired.

    A blank `expiry` is a withdrawal, not an accident: the class returns to `expiry_owed` and
    Branch I's queue shows it again. `fitness` and `supersedes` are refused.
    """
    if expiry is not None:
        fields = {**fields, "expiry": expiry}
    _guard(vocab.MANIFEST_INTEGRITY, fields)
    if not fields:
        raise ValueError("set_expiry needs a condition, or a blank to withdraw one and return the "
                         "class to Branch I's queue")
    if set(fields) != {"expiry"}:
        raise ValueError(f"set_expiry writes `expiry` and nothing else; got {sorted(fields)}")
    return _amend(k, vocab.MANIFEST_INTEGRITY, cls, {"expiry": _text(fields["expiry"]) or None})


def set_supersedes(k, cls: str, supersedes=None, **fields) -> dict:
    """Branch I's other move: the class this one replaces, or nothing.

    `supersedes` points at a class that must already exist -- the database's own foreign key is
    the guard, and a dangling supersession is exactly the drift the immune branch is supposed to
    prevent. `fitness` and `expiry` are refused.
    """
    if supersedes is not None:
        fields = {**fields, "supersedes": supersedes}
    _guard(vocab.MANIFEST_INTEGRITY, fields)
    if not fields:
        raise ValueError("set_supersedes needs a class, or a blank to withdraw the supersession")
    if set(fields) != {"supersedes"}:
        raise ValueError(f"set_supersedes writes `supersedes` and nothing else; got {sorted(fields)}")
    return _amend(k, vocab.MANIFEST_INTEGRITY, cls,
                  {"supersedes": _text(fields["supersedes"]) or None})


def _amend(k, drive: str, cls: str, values: dict) -> dict:
    """The one UPDATE path. The SET clause is built from the drive's OWN columns.

    `_guard` has already refused anything foreign; this second filter is the structural half of
    the same rule -- the SQL cannot name a column the drive does not own, whatever a future caller
    passes.
    """
    own = tuple(name for name in vocab.MANIFEST_DRIVE_FIELDS[drive] if name in values)
    if not own:
        raise ValueError(f"branch {drive} has no field to write in {sorted(values)}")
    if get(k, cls) is None:
        raise KeyError(f"no manifest class {cls!r}")
    with write_txn(k.wconn):
        k.wconn.execute(
            f"UPDATE record_manifest SET {', '.join(f'{name}=?' for name in own)}, updated_at=? "
            f"WHERE class=?",
            tuple(values[name] for name in own) + (now(), cls))
        if "expiry" in own:
            # The census state follows the condition, so Branch I's queue is a query rather than a
            # claim: a class with no expiry is owed one, and one with a condition is satisfied.
            state = vocab.MANIFEST_SATISFIED if values["expiry"] else vocab.MANIFEST_EXPIRY_OWED
            k.wconn.execute("UPDATE manifest_surveillance SET census_state=? WHERE class=?",
                            (state, cls))
        log_event(k.wconn, ENTITY, cls, None, None, k.actor,
                  f"branch {drive} set {', '.join(own)}")
    return get(k, cls)


# ── readers ───────────────────────────────────────────────────────────────────────────────
def get(k, cls: str) -> dict | None:
    row = k.wconn.execute(_SELECT + " WHERE m.class=?", (cls,)).fetchone()
    return dict(row) if row else None


def rows(k) -> list[dict]:
    return [dict(r) for r in k.wconn.execute(_SELECT + " ORDER BY m.class")]


def owed(k) -> list[dict]:
    """Branch I's queue: every class whose expiry condition is still owed.

    This is the census the birth opens, read back. A class that stays here is a capability nobody
    has aged -- the accretion the immune branch exists to prevent.
    """
    return [r for r in rows(k) if r["census_state"] == vocab.MANIFEST_EXPIRY_OWED]


def census(k) -> dict:
    """How many classes Branch I holds, and in which state. Derived from the rows, never stored."""
    counts = {state: 0 for state in vocab.MANIFEST_CENSUS}
    for r in rows(k):
        if r["census_state"] in counts:
            counts[r["census_state"]] += 1
    return {"classes": sum(counts.values()), **counts}


def redundancy(k) -> list[dict]:
    """Candidate collisions: classes that share a carrier and a consumer.

    A CANDIDATE GENERATOR, NOT A VERDICT, for the reason `bylaws/units.py` gives for its own
    redundancy report: two classes can share a carrier and a consumer and be doing different jobs.
    Nothing here retires anything, and nothing here writes -- the check runs at birth (its result
    is recorded in `manifest_surveillance.redundancy_of`) and again here, from the same rows.
    """
    out = []
    for r in k.wconn.execute(
            "SELECT carrier, consumer, COUNT(*) AS n, GROUP_CONCAT(class, ', ') AS classes "
            "FROM record_manifest GROUP BY carrier, consumer HAVING COUNT(*) > 1 "
            "ORDER BY carrier, consumer"):
        out.append({"carrier": r["carrier"], "consumer": r["consumer"], "count": r["n"],
                    "classes": sorted(str(r["classes"]).split(", "))})
    return out
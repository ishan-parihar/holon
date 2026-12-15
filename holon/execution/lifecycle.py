"""The automation lifecycle: autonomy is granted, not assumed.

WHY THIS EXISTS. An automation could be created, armed and left running with nothing recording
whether anyone had ever looked at it. The Chair asked for the opposite: every automation runs in
`testing` until its quality has been reviewed, and full autonomy is a deliberate flip
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.4).

THE RULES THIS MODULE HOLDS, and they are the whole design:

  * four states -- proposed, testing, production, retired -- declared in `vocab` (law 5), plus
    the B5 tombstone arc over the same table: draining -> tombstoned -> purged (a state, never
    a DELETE), and quarantined for store/FS faults; transitions are CAS on `generation` with
    intent replay (migration 0047), and purge/promotion are Chair-only;
  * testing is REAL work on the REAL cadence. A shadow mode would prove nothing, because "it
    operationalizes itself" is a claim about real runs;
  * **only the Chair may grant production.** The kernel may not, and neither may an employee. This
    is checked here rather than in the CLI, because a CLI check is one edit away from being
    bypassed and a transition function is not;
  * `retired -> production` is refused: a retired automation comes back through testing, so it
    cannot regain autonomy without being looked at again;
  * production may be DEMOTED to testing at any time, because a regression is exactly the case
    where autonomy should be withdrawn rather than defended.

Every change writes its actor, its time and its note, so "who trusted this, and when" is answerable
from the row rather than from a worklog.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from holon.core import vocab
from holon.core.db import log_event, now, write_txn
from holon.execution import breaker

CHAIR = vocab.CHAIR

# The legal transitions. Anything not listed here is refused, including a "transition" to the state
# the row is already in -- re-stamping a row is how a record of who changed what stops meaning
# anything.
_ALLOWED: dict[str, tuple[str, ...]] = {
    "proposed": ("testing", "retired", "quarantined"),
    "testing": ("production", "retired", "testing", "draining", "quarantined"),
    "production": ("testing", "retired", "draining", "quarantined"),
    "retired": ("testing", "draining", "quarantined"),
    "draining": ("tombstoned", "quarantined", "retired"),
    "tombstoned": ("purged", "quarantined"),
    "purged": (),
    "quarantined": ("draining", "testing", "retired"),
}

# The transitions only the Chair may make (B5). Promotion was already Chair-only
# (vocab.LIFECYCLE_FLIP); purge joins it, so no code path purges unattended.
_CHAIR_ONLY: frozenset[tuple[str, str]] = frozenset({vocab.LIFECYCLE_FLIP, ("tombstoned", "purged")})


class LifecycleError(RuntimeError):
    """A state change that would grant autonomy to the wrong actor, or skip a required state."""


@contextmanager
def _cas_txn(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """BEGIN IMMEDIATE for the CAS, without fighting a caller's open transaction.

    Kernel connections are autocommit, so `write_txn` takes the lock. A caller (or a
    hand-built fixture) already inside a transaction joins it: the CAS UPDATE is still
    atomic, and the outer owner commits.
    """
    if conn.in_transaction:
        yield conn
    else:
        with write_txn(conn) as c:
            yield c


def _check_kind(kind: str) -> None:
    if kind not in vocab.AUTOMATION_KINDS:
        raise ValueError(f"{kind!r} is not an automation kind; it must be one of "
                         f"{vocab.AUTOMATION_KINDS}")


def _check_state(state: str) -> None:
    if state not in vocab.AUTOMATION_STATES:
        raise ValueError(f"{state!r} is not an automation state; it must be one of "
                         f"{vocab.AUTOMATION_STATES}")


class Lifecycle:
    """The lifecycle table, read and written through one object.

    Deliberately small: every rule the Chair set is one `if` in `set_state`, in the one place a
    state can change. A second writer would be a second chance to get the flip wrong.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def row(self, kind: str, ref: str) -> sqlite3.Row | None:
        _check_kind(kind)
        return self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE kind=? AND ref=?", (kind, ref)).fetchone()

    def _cols(self, row: sqlite3.Row) -> set:
        """Row keys present on this connection's schema (pre-0047 fixtures lack the CAS columns)."""
        return set(row.keys())

    def generation_of(self, kind: str, ref: str) -> int | None:
        row = self.row(kind, ref)
        if row is None or "generation" not in self._cols(row):
            return None
        return int(row["generation"] or 0)

    def state_of(self, kind: str, ref: str) -> str | None:
        row = self.row(kind, ref)
        return row["state"] if row else None

    def is_production(self, kind: str, ref: str) -> bool:
        return self.state_of(kind, ref) == "production"

    def by_state(self, state: str) -> list[dict]:
        _check_state(state)
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle WHERE state=? ORDER BY kind, ref", (state,))]

    def all(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_lifecycle ORDER BY kind, ref")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def declare(self, kind: str, ref: str, *, actor: str, note: str | None = None) -> str:
        """Record a newly-declared automation. It starts PROPOSED, never testing or production.

        Proposed rather than testing because a declaration is not evidence: until the thing has run,
        nobody knows whether it works. A caller that wants it running moves it to testing explicitly,
        which is the moment a human can see it happen.
        """
        _check_kind(kind)
        if not ref:
            raise ValueError("an automation lifecycle row needs the id it is about")
        if self.row(kind, ref) is not None:
            raise LifecycleError(f"{kind}:{ref} already has a lifecycle row")
        self.conn.execute(
            "INSERT INTO automation_lifecycle (kind, ref, state, since, changed_by, note) "
            "VALUES (?,?,?,?,?,?)",
            (kind, ref, "proposed", now(), actor, note))
        return "proposed"

    def set_state(self, kind: str, ref: str, state: str, *, actor: str,
                  note: str | None = None, dossier: str | None = None,
                  probed: bool = False, expected_generation: int | None = None,
                  intent_id: str | None = None, subject_path: str | None = None) -> str:
        """Move a row to `state`, or refuse.

        The actor check for the flip lives HERE and not in the CLI: the grant of autonomy is the one
        transition worth protecting, and it must not depend on which command called this.
        """
        _check_kind(kind)
        _check_state(state)
        row = self.row(kind, ref)
        if row is None:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref} -- declare it first")
        current = row["state"]
        # INTENT REPLAY (B5): the same intent landing twice -- a crash after commit, a retry by
        # a successor -- converges instead of re-stamping. Checked before the already-in-state
        # refusal, because a replay IS a transition to the state the row is already in.
        if (intent_id is not None and "intent_id" in self._cols(row)
                and "intent_state" in self._cols(row) and current == state
                and row["intent_id"] == intent_id and row["intent_state"] == state):
            return state
        if current == state:
            raise LifecycleError(f"{kind}:{ref} is already {state}")
        if state not in _ALLOWED.get(current, ()):
            raise LifecycleError(
                f"{current} -> {state} is not a legal transition for {kind}:{ref}; "
                f"from {current} a row may go to {', '.join(_ALLOWED.get(current, ())) or 'nowhere'}")
        # THE FLIP. Only the Chair grants autonomy. `kernel` is not the Chair: the heartbeat runs
        # unattended, and a mechanism that can grant autonomy to itself on a timer is not a
        # mechanism with an owner.
        if (current, state) in _CHAIR_ONLY and actor != CHAIR:
            raise LifecycleError(
                f"only the Chair may move {kind}:{ref} from {current} to {state} (tried as {actor!r})")
        # THE FLIP NEEDS THE EVIDENCE. R4 gives the Chair the grant; R5 exists to produce what the
        # grant should rest on. `set_dossier` has said so in its docstring since it was written --
        # "a Chair flipping to production with no dossier attached is a decision taken without the
        # evidence R5 exists to produce" -- and nothing enforced it. It was prose.
        #
        # Narrow on purpose: only `testing -> production`. Retiring, returning to testing and
        # declaring all remain open without one, because none of them grant autonomy and a rule
        # that blocked them would be an obstacle rather than a guard. A BLANK string does not
        # count -- `dossier=""` is the absence of evidence wearing evidence's clothes.
        if (current, state) == vocab.LIFECYCLE_FLIP:
            attached = (dossier or "").strip() or (row["dossier"] or "").strip()
            if not attached:
                raise LifecycleError(
                    f"{kind}:{ref} may not move from testing to production without a quality "
                    f"dossier: R5 exists to produce the evidence this grant rests on. Attach one "
                    f"with `holon lifecycle dossier {ref}` or pass dossier=<path>")
            # A dossier that measured the history but never PROVED the automation still works is a
            # real and useful artefact -- it is what the heartbeat's sweep builds, and it cannot do
            # otherwise -- but it is not what objective 2 asks the grant to rest on. Objective 2
            # names both load-bearing parts: what it actually wrote, AND a twice-run regression
            # probe. A flip that accepted the first without the second would ratify the weaker
            # evidence while reading as if it had the stronger.
            #
            # `probed` defaults to 0 for every row written before migration 0039, so this refuses
            # the flip for the whole existing estate until each dossier is regenerated with a probe
            # command. That is deliberate: a Chair who wants the grant should run
            #     holon lifecycle dossier <ref> --probe '<its command>'
            # which is one command, and is the same command that produces the evidence worth having.
            if not (probed or row["probed"]):
                raise LifecycleError(
                    f"{kind}:{ref} has a dossier attached but its twice-run regression probe never "
                    f"ran, so the grant would rest on measured history without proof the automation "
                    f"still works. Run `holon lifecycle dossier {ref} --probe '<its command>'` "
                    f"(twice, and compare) and try again")
        # A BLANK `dossier` IS NOT AN INSTRUCTION TO ERASE THE POINTER. The guard above accepts a
        # stored path when the argument is blank -- right -- and then `COALESCE(?, dossier)` wrote
        # that blank over it, because SQLite returns the empty string rather than NULL. Promoting an
        # automation with `dossier=""` therefore produced a `production` row with no dossier, which
        # is the exact state the rule exists to prevent, reached through the command whose purpose
        # is to attach the evidence. Found by the round-26 review; the fix is to pass NULL when the
        # caller named nothing, so COALESCE keeps the stored value.
        # CAS (B5): apply only at the generation read above, inside BEGIN IMMEDIATE, and write
        # the hash-chained event in the same transaction. A lost CAS whose recorded intent
        # already landed at this target is a replay (return); any other loss is stale.
        with _cas_txn(self.conn) as conn:
            if "generation" in self._cols(row):
                expected = (int(row["generation"] or 0) if expected_generation is None
                            else expected_generation)
                cur = conn.execute(
                    "UPDATE automation_lifecycle SET state=?, since=?, changed_by=?, "
                    "note=COALESCE(?, note), dossier=COALESCE(?, dossier), probed=MAX(probed, ?), "
                    "generation=generation+1, intent_id=?, intent_state=?, "
                    "subject_path=COALESCE(?, subject_path) "
                    "WHERE kind=? AND ref=? AND generation=? AND state=?",
                    (state, now(), actor, note, (dossier or None), 1 if probed else 0,
                     intent_id, state, subject_path, kind, ref, expected, current))
                if cur.rowcount == 0:
                    fresh = conn.execute(
                        "SELECT * FROM automation_lifecycle WHERE kind=? AND ref=?",
                        (kind, ref)).fetchone()
                    if (intent_id is not None and fresh is not None
                            and "intent_id" in self._cols(fresh)
                            and "intent_state" in self._cols(fresh)
                            and fresh["intent_id"] == intent_id
                            and fresh["intent_state"] == state and fresh["state"] == state):
                        return state
                    raise LifecycleError(
                        f"stale generation for {kind}:{ref}: expected {expected}, "
                        f"the row has moved on; re-read and retry")
            else:
                # Pre-0047 schema (a fixture that has not applied the migration): legacy update,
                # so old fixtures keep testing the rules above.
                conn.execute(
                    "UPDATE automation_lifecycle SET state=?, since=?, changed_by=?, note=COALESCE(?, note), "
                    "dossier=COALESCE(?, dossier), probed=MAX(probed, ?) WHERE kind=? AND ref=?",
                    (state, now(), actor, note, (dossier or None), 1 if probed else 0, kind, ref))
            log_event(conn, "lifecycle", f"{kind}:{ref}", current, state, actor,
                      note or (f"{kind}:{ref} moved to {state}"))
        # THE GRANT OF AUTONOMY GETS A HASH-CHAINED EVENT, NOT JUST A COLUMN. This module wrote no
        # event at all -- MEASURED 2026-11-24: `SELECT count(*) FROM events WHERE entity='lifecycle'`
        # returned 0 while the table held 187 rows and 61 of them carried `changed_by='chair'`. The
        # `automation_lifecycle` row is MUTABLE: a later transition overwrites `state`, `since` and
        # `changed_by` in place, so the only record that an automation was granted autonomy, by whom
        # and when is the one that was just overwritten. Every other consequential transition in this
        # system goes through `log_event` (work statuses, authority, employees, schedules); the one
        # that grants autonomy was the exception, and it is the one an auditor would ask about first.
        #
        # `log_event` is the same primitive `Work._event` calls, so the chain is the same chain and
        # `holon audit verify` covers these rows without knowing they came from here.
        # (the hash-chained event was written inside the CAS transaction above)
        return state

    # -- tombstone operations (B5) ------------------------------------------------
    def transition_to_tombstone(self, kind: str, ref: str, paths, *, actor: str,
                                intent_id: str | None = None,
                                subject_path: str | None = None) -> str:
        """Drain, then tombstone: children before parents, never a live parent first.

        `paths` is this row's subject path (recorded as `subject_path`, or the row's stored
        one). Refuses when any non-tombstoned row's subject_path lies strictly under the
        target path: tombstoning a parent while a child still lives is how Home.ensure
        later recreates the parent for the child. The drain check is the FSM itself --
        `_ALLOWED` has no testing/production -> tombstoned edge, and the dossier sweep
        population is state IN ('testing','production'), so a draining row is already
        out of it. Replaying with the same `intent_id` after a mid-delete crash
        converges to tombstoned instead of erroring.
        """
        _check_kind(kind)
        target = str(subject_path or paths or "")
        row = self.row(kind, ref)
        if row is None:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref} -- declare it first")
        if target and "subject_path" in self._cols(row):
            target_resolved = Path(target).resolve()
            for other in self.conn.execute(
                    "SELECT kind, ref, state, subject_path FROM automation_lifecycle "
                    "WHERE subject_path IS NOT NULL AND subject_path != '' "
                    "AND state != 'tombstoned'", ()):
                child_resolved = Path(other["subject_path"]).resolve()
                if child_resolved != target_resolved and child_resolved.is_relative_to(target_resolved):
                    raise LifecycleError(
                        f"refusing to tombstone {kind}:{ref} at {target}: "
                        f"{other['kind']}:{other['ref']} at {other['subject_path']} is a "
                        f"non-tombstoned child; tombstone children before parents")
        state = row["state"]
        if state == "tombstoned":
            if (intent_id is not None and "intent_id" in self._cols(row)
                    and row["intent_id"] == intent_id):
                return "tombstoned"  # replay of the tombstone intent itself
            raise LifecycleError(f"{kind}:{ref} is already tombstoned")
        if state != "draining":
            self.set_state(kind, ref, "draining", actor=actor, intent_id=intent_id,
                           subject_path=target or None,
                           note=f"draining toward tombstone (intent {intent_id})")
        return self.set_state(kind, ref, "tombstoned", actor=actor, intent_id=intent_id,
                              subject_path=target or None,
                              note=f"tombstoned (intent {intent_id})")

    def quarantine(self, kind: str, ref: str, error: BaseException | str, *, actor: str) -> str:
        """Park a row after a store/FS fault. Deletes NOTHING and cascades to NOTHING.

        Only the error CLASS is recorded -- a fault message can carry paths or secret-bearing
        store content, and the manifest must stay redacted (test 6). Revocable by Chair/kernel
        via quarantined -> draining/testing/retired in `_ALLOWED`.
        """
        return self.set_state(kind, ref, "quarantined", actor=actor,
                              note=f"quarantined after {type(error).__name__}: "
                                   f"deletes nothing, cascades nowhere")

    def manifest(self) -> dict:
        """The redacted registry picture: counts and rows, never note/dossier content.

        `note` and `dossier` render as present/absent booleans and `subject_path` as its
        basename, so a manifest is safe to paste into an incident or a run result.
        """
        rows = self.all()
        counts: dict[str, int] = {}
        rendered = []
        for r in rows:
            key = f"{r['kind']}/{r['state']}"
            counts[key] = counts.get(key, 0) + 1
            rendered.append({
                "kind": r["kind"], "ref": r["ref"], "state": r["state"],
                "generation": r.get("generation"), "intent_id": r.get("intent_id"),
                "since": r.get("since"), "changed_by": r.get("changed_by"),
                "subject": (Path(r["subject_path"]).name if r.get("subject_path") else None),
                "dossier_present": bool((r.get("dossier") or "").strip()),
                "note_present": bool((r.get("note") or "").strip()),
            })
        return {"generated_at": now(), "total": len(rows), "counts": counts, "rows": rendered}

    def set_dossier(self, kind: str, ref: str, path: str, *, probed: bool = False) -> None:
        """Attach the quality dossier's location, without changing state.

        Separated from `set_state` because a dossier is evidence, and evidence arriving is not a
        state change. A Chair flipping to production with no dossier attached is a decision taken
        without the evidence R5 exists to produce.

        `probed` records whether the dossier's twice-run regression probe actually RAN (migration
        0039). The distinction is the whole of objective 2's second clause: a dossier can measure
        what an automation wrote without ever proving it still works, and the heartbeat's sweep does
        exactly that -- it cannot probe, because re-running an operation's own command could have
        side effects. So a swept dossier is attached-but-unproved, which is a truthful state, and the
        flip gate below treats it differently from a proved one.
        """
        cur = self.conn.execute(
            "UPDATE automation_lifecycle SET dossier=?, probed=? WHERE kind=? AND ref=?",
            (path, 1 if probed else 0, kind, ref))
        if cur.rowcount == 0:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref}")

    def purge_orphan(self, orphans: list[tuple[str, str]], *, actor: str = CHAIR,
                     note: str | None = None) -> tuple[int, list[dict]]:
        """Retire every lifecycle row whose subject no longer exists.

        An orphan is a row that names a schedule or an adopted unit which is gone. The row is
        AUDIT HISTORY -- `set_state` already writes a hash-chained event for every transition, so
        retiring it keeps the actor, the time and the reason, and a DELETE would erase all three
        (law 7). So this retires through `set_state`, which refuses what it refuses.

        Returns `(retired, refused)`: the count that actually changed state, and one
        `{"kind", "ref", "error"}` per row `set_state` would not touch -- an unknown kind, an
        empty ref, a row already retired. The caller reports those, because reporting a row the
        command cannot governance-touch is what law 7 requires; erasing it was never an option.

        Why it lives HERE and not in the CLI: `lifecycle adopt --prune-orphans` was the last
        command in the kernel writing a store by hand, and this table's rules (which transitions
        are legal, who may make them) are one `if` each in `set_state`. A second writer in
        `cli.py` is a second chance to get them wrong.
        """
        pruned, refused = 0, []
        for kind, ref in orphans:
            try:
                self.set_state(kind, ref, "retired", actor=actor,
                               note=note or "pruned: no such subject")
                pruned += 1
            except (LifecycleError, ValueError) as e:
                # NO LAST-RESORT DELETE. A row that cannot be retired is a row this command
                # cannot governance-touch; destroying it would destroy the actor and the reason.
                refused.append({"kind": kind, "ref": ref, "error": f"cannot retire: {e}"})
        return pruned, refused


def subject_key_for(conn, kind: str, ref: str) -> str:
    """The breaker/dossier subject key for a lifecycle row.

    ONE AUTOMATION, THREE IDENTITY SPACES. `automation_lifecycle` keys an operation by its SCHEDULE
    id (`sch_…`), because that is what an operator enables and disables. The breaker and the dossier
    key it by its TEMPLATE task id (`template:tsk_…`), because that is what is stable across
    firings. Adopted units are named by their unit, not by a row id. Left unjoined, a dossier asked
    for by schedule id reported zero runs for a live operation -- which reads as "this automation has
    never done anything" rather than as "I asked with the wrong id".

    This is the one place the three are translated, so no caller has to know which it holds.
    """
    if kind not in vocab.AUTOMATION_KINDS:
        raise ValueError(f"{kind!r} is not an automation kind; it must be one of "
                         f"{vocab.AUTOMATION_KINDS}")
    if kind == "operation":
        row = conn.execute("SELECT template_id FROM schedules WHERE id=?", (ref,)).fetchone()
        template = row["template_id"] if row else None
        if not template:
            raise ValueError(
                f"operation {ref!r} has no template: a recurring schedule without one has no stable "
                f"identity to key a gate or a dossier by")
        return breaker.subject_key("template", template)
    if kind == "wake":
        # AN UNKNOWN ID RAISES HERE TOO. This branch returned `schedule:<ref>` with no lookup at all,
        # so an id nothing held produced a key naming a schedule that does not exist -- the defect
        # round 30 fixed for `adopted`, in the branch one `if` above. Found by the round-32 review.
        # A wake IS a schedule, so the check is a schedules lookup.
        row = conn.execute("SELECT id FROM schedules WHERE id=?", (ref,)).fetchone()
        if row is None:
            raise ValueError(
                f"wake schedule {ref!r} is not in the schedules table: there is no row to name a "
                f"subject key by, and a key built from the id alone would name nothing")
        return breaker.subject_key("schedule", ref)
    # adopted: the unit name is the identity, because the row id is the kernel's bookkeeping.
    #
    # AN UNKNOWN ID RAISES, AS IT DOES FOR AN OPERATION. This read `row["unit"] if row else ref`, so
    # an id with no row returned `adopted:<the id>` -- a subject key naming an automation that does
    # not exist. Every consumer then described nothing and reported it as a live automation: the
    # dossier's measured writes said zero, the breaker gated a subject nobody runs, the window
    # counted a schedule that is not there. Found by the round-26 review and confirmed against the
    # live estate, where `adopted:auto_nope` came back without a word while `operation:sch_nope`
    # raised. A wrong id must not look like a right one.
    row = conn.execute("SELECT unit FROM adopted_automations WHERE id=?", (ref,)).fetchone()
    if row is None:
        raise ValueError(
            f"adopted automation {ref!r} is not in the registry: there is no row to name a subject "
            f"key by, and a key built from the id alone would name nothing")
    return breaker.subject_key("adopted", row["unit"])

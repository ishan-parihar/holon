# CONTEXT PACK — context-pack-2026-11-22-round-55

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

# FILE: research/audits/context-pack-2026-11-22-round-55/ASK.md (lines 1,48)

# What this round asks

Four prior reviews found twelve instances of one shape: **a reader asking about a different set
than its writer records.** All twelve were closed. Rounds 41-54 then changed code that no external
reviewer has seen. This round reviews only that.

## 1. The coverage check (`_lifecycle_coverage`)

It exists because the live estate was measured ungoverned:

    125 lifecycle rows, all `testing`
    62 operation rows keyed by SCHEDULE ids, 0 of which exist as tasks
    58 recurring tasks with no lifecycle row

Each of those 62 rows was individually valid; none governed anything. Every other doctor check
validates an item, so none could see a missing one.

Read the code and answer:

- Does each query ask exactly what its comment claims? An `operation`'s ref is the recurring
  TASK's id; a `wake` row's ref is a schedule id; an `adopted` row's ref is an adopted id. Are
  the three joins right, and are they the same joins `subject_key_for` and `gated_task_ids` make?
- It is a WARNING. Is that the right severity given the consequence -- 58 operations that will
  not fire until promoted?
- What does it NOT count that it should?

## 2. The adopt command (`holon lifecycle adopt`)

Report-only by default; `--apply` declares; `--then-testing` prevents the pause;
`--prune-orphans` deletes rows whose ref no longer resolves.

- `--prune-orphans` issues a raw `DELETE FROM automation_lifecycle`. Law 4 says status changes go
  through a writer. Is a lifecycle row a status change, and is a raw DELETE here correct?
- It is `chair` actor. Should it be?
- What happens if it is run twice? If it is interrupted halfway? If two run at once?
- Does it report what it did accurately when a declare raises?

## 3. Rank what is left

Order by who it hurts: stops healthy work > lets broken work run > audit. The prior round's
ordering was accepted; challenge it if the newer code changed the balance.

## Rules

- Cite file and function. A finding without a locator cannot be verified.
- Label each `confirmed` (traced in the source in front of you) or `plausible`.
- Name what would falsify it.
- Say plainly if a mechanism is sound. That is a real answer and I will record it as one.

# SECTION B-NEW

# FILE: research/audits/context-pack-2026-11-22-round-55/NEW-code-doctor-coverage.py (lines 1,80)

# EXTRACT: holon/integrity/doctor.py :: _lifecycle_coverage (round 51, unreviewed)
def _lifecycle_coverage(k, add) -> None:
    """Every automation this instance runs has a lifecycle row -- and every row's ref resolves.

    MEASURED LIVE 2026-11-22: 125 lifecycle rows, all `testing`, and

        62 operation rows  keyed by SCHEDULE ids, of which 0 exist as tasks
        58 recurring tasks with no lifecycle row at all
         0 adopted automation undeclared

    So all 62 `operation` rows are individually valid -- a real schedule id, a real state, a real
    timestamp -- and not one of them governs anything. A recurring task asks for its state and gets
    `None`, which reads as "not governed", which is the pre-re-architecture behaviour. The
    re-architecture was applied and nothing noticed, because **nothing counted**.

    Every other check in this file validates an item; none could see a missing one, and this one went
    missing in bulk. That is the same blind spot the ledger guards were written for in round 50.

    A WARNING, not an error: the estate was in this state before this check existed and nothing broke.
    But objective 4 -- the lifecycle applied to all operations, wake schedules and adopted units -- is
    not currently true of the LIVE instance, only of the code, and the Chair should read that before
    enabling the flags in section 5o of the design record. An error would be read as a crash rather
    than as a migration that has not run.

    The message names the command, because the fix is mechanical once the gap is seen:
    `holon lifecycle testing <ref> --kind <kind>` declares when the row is absent and moves it to
    testing when it is not -- there is no separate `declare` verb, and naming one that does not
    exist sends the operator to --help for nothing.
    """
    conn = getattr(k, "wconn", None)
    if conn is None:
        return
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "automation_lifecycle" not in tables:
            return
        undeclared = 0
        # An OPERATION's ref is the recurring TASK's id -- `subject_key_for` resolves it to the
        # template through it. A row keyed by a schedule id names nothing, and a schedule id looks
        # exactly as much like an id as a task id does.
        undeclared += conn.execute(
            "SELECT count(*) FROM tasks t WHERE t.recurring=1 AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='operation' AND l.ref=t.id)").fetchone()[0]
        if "adopted_automations" in tables:
            undeclared += conn.execute(
                "SELECT count(*) FROM adopted_automations a WHERE NOT EXISTS ("
                "  SELECT 1 FROM automation_lifecycle l "
                "  WHERE l.kind='adopted' AND l.ref=a.id)").fetchone()[0]
        if "schedules" in tables:
            undeclared += conn.execute(
                "SELECT count(*) FROM schedules s WHERE s.kind='wake' AND NOT EXISTS ("
                "  SELECT 1 FROM automation_lifecycle l "
                "  WHERE l.kind='wake' AND l.ref=s.id)").fetchone()[0]
        orphaned = 0
        orphaned += conn.execute(
            "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='operation' "
            "AND NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id=l.ref)").fetchone()[0]
        if "schedules" in tables:
            orphaned += conn.execute(
                "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='wake' "
                "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)").fetchone()[0]
        if "adopted_automations" in tables:
            orphaned += conn.execute(
                "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='adopted' "
                "AND NOT EXISTS (SELECT 1 FROM adopted_automations a WHERE a.id=l.ref)"
                ).fetchone()[0]
    except Exception:
        return          # a read that cannot run is not this check's finding
    if undeclared or orphaned:
        add("warning", "lifecycle.coverage",
            f"{undeclared} automation{'s' if undeclared != 1 else ''} the kernel runs "
            f"ha{'ve' if undeclared != 1 else 's'} no lifecycle row"
            + (f", and {orphaned} row{'s' if orphaned != 1 else ''} name a subject that no longer "
               f"exists" if orphaned else "")
            + " -- the lifecycle governs code, not this instance. Declare them "
              "(`holon lifecycle testing <ref> --kind <kind>`) before enabling the flags "
              "in the design record")


# SECTION C-NEW

# FILE: research/audits/context-pack-2026-11-22-round-55/NEW-code-cli-adopt.py (lines 1,83)

# EXTRACT: holon/cli.py :: lifecycle adopt (round 54, unreviewed)
@command("lifecycle adopt", "chair",
         "declare every automation the kernel runs that has no lifecycle row, and report the rows "
         "whose subject no longer exists. Dry-run unless --apply: declaring starts an automation at "
         "proposed, and a proposed automation does not fire",
         arg("--apply", action="store_true",
             help="actually declare (default reports only). Each declared automation lands at "
                  "proposed and will NOT fire until it is moved to testing"),
         arg("--then-testing", action="store_true",
             help="with --apply, move each newly declared automation straight to testing so nothing "
                  "stops firing. This is the only form that changes no behaviour"),
         arg("--prune-orphans", action="store_true",
             help="with --apply, delete lifecycle rows whose ref no longer resolves"))
def cmd_lifecycle_adopt(args, k):
    """R1/R4: the lifecycle governs what the kernel RUNS, and nothing counted.

    Round 51 measured the live estate: 58 recurring tasks with no lifecycle row, and 62 `operation`
    rows keyed by SCHEDULE ids where task ids belong -- each individually valid, none governing
    anything. `holon doctor` reports it as `lifecycle.coverage`; this is the repair.

    Dry-run by default because the naive form STOPS every declared automation: `declare()` starts at
    `proposed`, and a proposed automation does not fire. `--then-testing` is the form that makes R4
    true without an outage, and the help says so.
    """
    lc = _lifecycle(k)
    pending: list[tuple[str, str]] = []
    for r in k.wconn.execute(
            "SELECT t.id FROM tasks t WHERE t.recurring=1 AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='operation' AND l.ref=t.id) ORDER BY t.id"):
        pending.append(("operation", r[0]))
    for r in k.wconn.execute(
            "SELECT a.id FROM adopted_automations a WHERE NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='adopted' AND l.ref=a.id) ORDER BY a.id"):
        pending.append(("adopted", r[0]))
    for r in k.wconn.execute(
            "SELECT s.id FROM schedules s WHERE s.kind='wake' AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='wake' AND l.ref=s.id) ORDER BY s.id"):
        pending.append(("wake", r[0]))
    orphans = []
    for kind, table in (("operation", "tasks"), ("wake", "schedules"),
                        ("adopted", "adopted_automations")):
        for r in k.wconn.execute(
                f"SELECT l.ref FROM automation_lifecycle l WHERE l.kind=? AND NOT EXISTS ("
                f"  SELECT 1 FROM {table} t WHERE t.id=l.ref)", (kind,)):
            orphans.append((kind, r[0]))
    if not args.apply:
        _out(args, {"pending": [{"kind": kd, "ref": rf} for kd, rf in pending],
                    "orphans": [{"kind": kd, "ref": rf} for kd, rf in orphans],
                    "would_stop": len(pending) if not args.then_testing else 0},
             "\n".join(
                 [f"{len(pending)} automation(s) have no lifecycle row:"]
                 + [f"  {kd} {rf}" for kd, rf in pending]
                 + ([""] if pending else [])
                 + [f"{len(orphans)} lifecycle row(s) name a subject that no longer exists:"]
                 + [f"  {kd} {rf}" for kd, rf in orphans]
                 + ["", "Nothing was changed. --apply declares them; add --then-testing so they do "
                      "not stop firing; --prune-orphans removes the rows above."]))
        return
    declared = []
    for kd, rf in pending:
        try:
            state = lc.declare(kd, rf, actor=vocab.CHAIR,
                               note="adopted by lifecycle adopt (round 51 coverage repair)")
            if args.then_testing and state == "proposed":
                state = lc.set_state(kd, rf, "testing", actor=vocab.CHAIR)
            declared.append({"kind": kd, "ref": rf, "state": state})
        except Exception as e:
            declared.append({"kind": kd, "ref": rf, "error": str(e)})
    pruned = 0
    if args.prune_orphans:
        for kd, rf in orphans:
            k.wconn.execute("DELETE FROM automation_lifecycle WHERE kind=? AND ref=?", (kd, rf))
            pruned += 1
    _out(args, {"declared": declared, "pruned": pruned},
         f"declared {len(declared)} ({sum(1 for d in declared if d.get('state') == 'testing')} at "
         f"testing), pruned {pruned} orphan(s)"
         + ("" if args.then_testing else
            " -- they are at PROPOSED and will not fire until moved to testing"))



# SECTION D-SEAM

# FILE: holon/execution/lifecycle.py (lines 1,232)

"""The automation lifecycle: autonomy is granted, not assumed.

WHY THIS EXISTS. An automation could be created, armed and left running with nothing recording
whether anyone had ever looked at it. The Chair asked for the opposite: every automation runs in
`testing` until its quality has been reviewed, and full autonomy is a deliberate flip
(`docs/design/2026-11-21-automation-rearchitecture.md` §3.4).

THE RULES THIS MODULE HOLDS, and they are the whole design:

  * four states -- proposed, testing, production, retired -- declared in `vocab` (law 5);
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

from holon.core import vocab
from holon.execution import breaker

CHAIR = vocab.CHAIR

# The legal transitions. Anything not listed here is refused, including a "transition" to the state
# the row is already in -- re-stamping a row is how a record of who changed what stops meaning
# anything.
_ALLOWED: dict[str, tuple[str, ...]] = {
    "proposed": ("testing", "retired"),
    "testing": ("production", "retired", "testing"),
    "production": ("testing", "retired"),
    "retired": ("testing",),
}


class LifecycleError(RuntimeError):
    """A state change that would grant autonomy to the wrong actor, or skip a required state."""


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
            (kind, ref, "proposed", _now(), actor, note))
        return "proposed"

    def set_state(self, kind: str, ref: str, state: str, *, actor: str,
                  note: str | None = None, dossier: str | None = None) -> str:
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
        if current == state:
            raise LifecycleError(f"{kind}:{ref} is already {state}")
        if state not in _ALLOWED.get(current, ()):
            raise LifecycleError(
                f"{current} -> {state} is not a legal transition for {kind}:{ref}; "
                f"from {current} a row may go to {', '.join(_ALLOWED.get(current, ())) or 'nowhere'}")
        # THE FLIP. Only the Chair grants autonomy. `kernel` is not the Chair: the heartbeat runs
        # unattended, and a mechanism that can grant autonomy to itself on a timer is not a
        # mechanism with an owner.
        if (current, state) == vocab.LIFECYCLE_FLIP and actor != CHAIR:
            raise LifecycleError(
                f"only the Chair may move {kind}:{ref} from testing to production (tried as {actor!r})")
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
        # A BLANK `dossier` IS NOT AN INSTRUCTION TO ERASE THE POINTER. The guard above accepts a
        # stored path when the argument is blank -- right -- and then `COALESCE(?, dossier)` wrote
        # that blank over it, because SQLite returns the empty string rather than NULL. Promoting an
        # automation with `dossier=""` therefore produced a `production` row with no dossier, which
        # is the exact state the rule exists to prevent, reached through the command whose purpose
        # is to attach the evidence. Found by the round-26 review; the fix is to pass NULL when the
        # caller named nothing, so COALESCE keeps the stored value.
        self.conn.execute(
            "UPDATE automation_lifecycle SET state=?, since=?, changed_by=?, note=COALESCE(?, note), "
            "dossier=COALESCE(?, dossier) WHERE kind=? AND ref=?",
            (state, _now(), actor, note, (dossier or None), kind, ref))
        return state

    def set_dossier(self, kind: str, ref: str, path: str) -> None:
        """Attach the quality dossier's location, without changing state.

        Separated from `set_state` because a dossier is evidence, and evidence arriving is not a
        state change. A Chair flipping to production with no dossier attached is a decision taken
        without the evidence R5 exists to produce.
        """
        cur = self.conn.execute(
            "UPDATE automation_lifecycle SET dossier=? WHERE kind=? AND ref=?", (path, kind, ref))
        if cur.rowcount == 0:
            raise LifecycleError(f"no lifecycle row for {kind}:{ref}")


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


def _now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

# SECTION E-BASE

# FILE: holon/execution/breaker.py (lines 1,592)

"""The breaker: a per-subject circuit breaker with a half-open probe.

WHY THIS EXISTS. The previous breaker derived its state from `runs` joined to `tasks`, grouped by
`(parent_id, stage)` -- a per-firing key. Recurring work gets a NEW work and a NEW `parent_id` on
every firing, so the count reset to zero each time and the breaker never engaged. Measured live on
2026-11-20: one template had **286 works and 151 failed runs** while its schedule read
`failure_streak=0`. That is the estate's worst offender, never once backed off.

Three further defects it fixes:

  * It filtered `status='failed'`, so the 47 timeout runs -- a harness stopped at its deadline --
    were invisible to it.
  * It keyed on nothing but `(work, stage)`, so there was no way to say "this OPERATION keeps
    failing" across its firings.
  * A time-based ladder re-arms a broken thing on a timer. The 10-minute doubling capped at a day
    still means a deterministically failing job gets a fresh chance every day, forever.

THE DESIGN (docs/design/2026-11-21-automation-rearchitecture.md §3):

  * the key is the SUBJECT (`template:`, `work:`, `employee:`, `schedule:`), which is stable across
    firings -- this is the actual fix;
  * the PRIMARY classification is the BOUNDARY (which step the kernel just ran), because it is
    populated on 100% of attempts while `runs.failure_class` is NULL or 'unknown' on 80% of them;
  * `FAILURE_CLASSES` demotes to mechanism metadata that selects a retry budget inside `execution`;
  * a gate releases through a HALF-OPEN probe -- `gated -> probing -> clear | gated` -- never on a
    clock, and a failed probe does not refund the retries already spent.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from holon.core import vocab

# The subject kinds a breaker row may name. A dispatch that failed before it claimed work has no
# work to key on, so the dispatch target is the subject -- which is why this is not simply
# "template or work".
# `adopted` names a unit the kernel WATCHES rather than runs -- a systemd timer or a crontab entry
# recorded in the adopted registry. It is here because R7 puts the lifecycle over adopted units too,
# and a lifecycle whose subjects cannot be keyed cannot be gated, measured or reported on.
SUBJECT_KINDS = ("template", "work", "employee", "schedule", "adopted")


def subject_key(kind: str, ref: str) -> str:
    """The stable name of the thing that keeps failing.

    `template:<task_id>` for a recurring operation is the load-bearing one: two firings of one
    operation are two works and ONE subject, so the streak accumulates across them instead of
    resetting. Keying on the work is what made the old breaker inert.
    """
    if kind not in SUBJECT_KINDS:
        raise ValueError(f"{kind!r} is not a breaker subject kind; it must be one of {SUBJECT_KINDS}")
    if not ref:
        raise ValueError("a breaker subject needs the id it is about")
    return f"{kind}:{ref}"


def disposition_for(boundary: str, failure_class: str | None) -> tuple[str, int]:
    """What to do about a failure, and how many attempts it gets first.

    Returns `(mode, retry_budget)`. The boundary decides the mode; the class only picks the budget
    inside `execution`, because the class is absent on most failures and the boundary never is.

    A boundary this build does not know is refused rather than guessed: a silent default here would
    put an unknown failure mode into the breaker's rows, and a row with a mode nothing reads is a
    failure nobody sees.
    """
    if boundary not in vocab.BREAKER_BOUNDARIES:
        raise ValueError(f"{boundary!r} is not a breaker boundary; it must be one of "
                         f"{vocab.BREAKER_BOUNDARIES}")
    if boundary == "dispatch":
        # A DISPATCH CRASH gets ONE retry, not zero. The distinction is what the failure IS: an
        # operational REFUSAL is a condition that will still hold on the next attempt (a spent
        # allowance, an active backoff), so spending an attempt on it buys nothing. A CRASH is an
        # event -- the process raised -- and a single crash is not a pattern. Measured live
        # 2026-11-21: exactly 6 crashes all-time on 3 schedules, all on one day, each a single
        # event; budget 0 would have gated all three permanently on the first crash, and nothing
        # would ever clear them because a gate must not open on a clock.
        #
        # One retry lets a transient crash pass while a schedule that crashes again is gated --
        # which is the shape the breaker is for. Note the recorder only routes CRASHES here; a
        # refusal is deliberately not recorded at all (see `Kernel.record_dispatch`).
        return "operational", 1
    if boundary == "contract_rubric":
        return "rubric", max(0, vocab.BREAKER_THRESHOLDS["rubric"] - 1)
    if boundary == "verification_efficacy":
        return "efficacy", 0
    # execution: the class chooses the budget.
    cls = failure_class or None
    if cls in ("permission", "missing_dependency", "invalid_configuration", "tools_refused"):
        return "operational", 0
    if cls == "command_error":
        # It ran, and reported failure. A second attempt is the same command failing the same way,
        # so this is efficacy: no retry, a rework.
        return "efficacy", 0
    if cls in ("route_timeout", "deadline", "no_output"):
        return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)
    # NULL and 'unknown': ONE retry, not zero. FOUND BY THE ROUND-32 REVIEW (S1): with zero, the
    # FIRST unclassified failure gates, and a NULL class has no `[breaker] class_checks` key, so
    # `check_id` is None and `enter_probing` refuses it -- the gate cannot auto-re-arm and only the
    # Chair's release clears it. That is 615 of 758 failed runs on this estate (81.1%) frozen by a
    # single hiccup the classifier could not name. The absence of a class is the classifier's
    # SILENCE, not evidence of a broken automation, so it gets the benefit of the doubt. Not three
    # either: a pattern of unclassified failures is still a pattern, and two in a row stops.
    if cls is None or cls == "unknown":
        return "agent", 1
    # Any OTHER class: a real, named cause the disposition above did not claim. It keeps the
    # class's own budget rather than a guess.
    return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Breaker:
    """The gate table, read and written through one object.

    Every method is a single transaction or a single statement, because this is consulted on the
    claim path: a breaker that takes a second lock is a breaker that stops the heartbeat.
    """

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn

    # ── reads ────────────────────────────────────────────────────────────────────
    def gate(self, subject: str, stage: str) -> sqlite3.Row | None:
        return self.conn.execute(
            "SELECT * FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage)).fetchone()

    def streak(self, subject: str, stage: str) -> int:
        row = self.gate(subject, stage)
        return int(row["streak"]) if row else 0

    def is_gated(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "gated"

    def is_gated_at_any_stage(self, subject: str) -> bool:
        """Whether this subject is gated at ANY boundary, not just one named stage.

        A reader that names a stage cannot find a gate recorded at another: `schedule_gated` asked
        `is_gated("schedule:<id>", "execute")` while a dispatch CRASH is recorded at stage `dispatch`
        -- a BOUNDARY, not a task stage -- so a schedule the breaker had stopped kept firing. Same
        defect as round 11, one reader over.

        One indexed lookup on `(subject_key, state)`, and False when the breaker is off or has no
        gates at all.
        """
        return bool(self.conn.execute(
            "SELECT 1 FROM automation_gates WHERE subject_key=? AND state='gated' LIMIT 1",
            (subject,)).fetchone())

    def is_probing(self, subject: str, stage: str) -> bool:
        row = self.gate(subject, stage)
        return bool(row) and row["state"] == "probing"

    def gated_subjects(self) -> list[dict]:
        """Every OPEN gate: `gated`, and `probing` -- a gate whose one probe has not resolved.

        `state='gated'` alone hid a released gate whose probe never ran, because the probe may never
        run at all: the work was deleted, the dispatch crashed before creating a run, or the schedule
        was retired in the meantime. The row then vanished from `holon lifecycle gates` and
        `release()` refused it (`is_gated` is False), so there was no operator path back. That is the
        same defect as a gate with no release, one state over.

        A `probing` gate is NOT reported as blocking -- `is_gated` stays False and the claim path
        ignores it, correctly, because the whole point of releasing is to let one run through. It is
        reported so the operator can see the probe is outstanding and re-release it.
        """
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates WHERE state IN ('gated','probing') "
            "ORDER BY gated_at")]

    def list_gates(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM automation_gates ORDER BY gated_at, subject_key")]

    # ── writes ───────────────────────────────────────────────────────────────────
    def record_failure(self, subject: str, stage: str, mode: str, *, retry_after: int | None = None,
                       check_id: str | None = None, note: str | None = None) -> str:
        """Count a failure and gate the subject once it has spent its budget.

        Returns the resulting state: `'gated'`, `'probing'` or `'retrying'`. The streak is
        incremented on the row whether or not it gates, because the whole point is that it survives
        across firings -- that is the defect this class exists to fix.
        """
        if mode not in vocab.FAILURE_MODES:
            raise ValueError(f"{mode!r} is not a failure mode; it must be one of {vocab.FAILURE_MODES}")
        row = self.gate(subject, stage)
        n = (int(row["streak"]) if row else 0) + 1
        # THE BUDGET, NOT THE MODE, DECIDES. `disposition_for` computes how many attempts a
        # failure deserves (0 for a refused environment, 1 for an undiagnosed one, the agent
        # threshold for a transient route failure) and `retry_after` carries it here. Recomputing
        # it from `mode` alone applied the full agent budget to the 81% of failures that carry no
        # class at all -- the one group nobody has diagnosed.
        limit = vocab.BREAKER_THRESHOLDS[mode] if retry_after is None else max(0, int(retry_after)) + 1
        # A GATED SUBJECT STAYS GATED. Found by the round-26 review: with two runs of one subject
        # in flight -- which `unlimited` makes likely, since it drops the per-department concurrency
        # ceiling -- the first can close `operational` (limit 1, so it gates) and the second
        # `agent` (retry_after 3, so limit 4). `n = 2 < 4` then wrote `retrying` OVER the gate.
        # A second failure unlocked the gate. That inverts the breaker: a subject that has failed
        # twice is more proven broken, not less, and the mode with the larger budget must not
        # overwrite the mode that already gated it. Only a probe resolving or the Chair's release
        # opens a gate.
        already_gated = bool(row) and row["state"] in ("gated", "probing")
        gated = already_gated or n >= limit
        state = "gated" if gated else "retrying"
        # ...and the mode that gated is the mode that names the repair: `operational` means fix a
        # dependency, `efficacy` means the prompt or the criterion. Letting a later transient
        # failure relabel it `agent` -- "the body kept dying" -- sends the operator to the wrong
        # fix, which is the failure round 24 closed for refusals.
        if already_gated:
            mode = row["mode"]
        # A caller that named no check must not erase the binding that says what repairs this. Same
        # class of bug round 15 fixed for probes: `ON CONFLICT ... check_id=excluded.check_id`
        # wrote NULL over `unit.down`.
        bound = check_id if (check_id or "").strip() else (row["check_id"] if row else None)
        self.conn.execute(
            "INSERT INTO automation_gates "
            "(subject_key, stage, state, mode, streak, gated_at, check_id, note, probe_at) "
            "VALUES (?,?,?,?,?,?,?,?,NULL) "
            "ON CONFLICT(subject_key, stage) DO UPDATE SET "
            "state=excluded.state, mode=excluded.mode, streak=excluded.streak, "
            "gated_at=excluded.gated_at, check_id=excluded.check_id, note=excluded.note, "
            "probe_at=NULL",
            (subject, stage, state, mode, n,
             _now() if gated else (row["gated_at"] if row else None), bound, note))
        return state

    def revert_stale_probes(self, older_than_s: int = 900) -> int:
        """Return probes older than `older_than_s` to `gated`. Returns the count reverted.

        `probe_at` was written when a gate was released and cleared when it resolved, and nothing
        read it. This is the read: a probe opened fifteen minutes ago with no run behind it is not in
        flight, and a reader must not be told it is.

        Fifteen minutes because the heartbeat is two minutes: a probe that has not resolved in seven
        ticks was not going to. The row goes back to `gated`, which is the honest state -- it is
        visible in `lifecycle gates` and the Chair can release it again.

        Called from the heartbeat beside `sweep_orphans`, which does the same job for a gate whose
        subject went away.
        """
        # THE CUTOFF IS COMPUTED IN PYTHON, NOT BY SQLITE. `probe_at` is written by `_now()` as
        # `YYYY-MM-DDTHH:MM:SS.ffffffZ`; SQLite's `datetime('now', ?)` emits
        # `YYYY-MM-DD HH:MM:SS`. The two differ at index 10 -- 'T' (0x54) against ' ' (0x20) --
        # so whenever both fall on the same UTC date the comparison asks `'T' < ' '`, which is
        # always False. A same-day probe never reverted: it stayed `probing`, which means
        # un-excluded, until the next UTC day -- 24 hours, not the fifteen minutes this method
        # promises. Round 9 fixed this exact class of bug in `window.py`; round 15 reintroduced
        # it here.
        cutoff = _utcnow() - timedelta(seconds=int(older_than_s))
        cut = cutoff.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        n = self.conn.execute(
            "SELECT count(*) FROM automation_gates WHERE state='probing' AND probe_at IS NOT NULL "
            "AND probe_at < ?", (cut,)).fetchone()[0]
        if not n:
            return 0
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE state='probing' AND probe_at IS NOT NULL AND probe_at < ?",
            (_now(), cut))
        return int(n)

    def sweep_orphans(self) -> int:
        """Drop gates whose subject has no work left to gate. Returns the count dropped.

        WHY A SWEEP. A `work:` gate is written when a one-off work fails, and a one-off work can be
        cancelled, replanned or garbage-collected. Nothing then clears its gate: `gated_task_ids()`
        finds no ready task to exclude, and the claim path stops consulting it — while
        `holon lifecycle gates` lists it forever, and a Chair release of it opens a probe run for
        work that does not exist.

        A gate that outlives its subject is the same defect class as a gate with no release: the
        mechanism stops something and then cannot be cleaned up, so it accumulates. Found while
        answering "can an automation get permanently stuck?" — it can, without ever having been
        gated in a way anyone sees.

        `template:` gates are kept unconditionally. A recurring operation may have no firing in
        flight at the moment of the sweep, and its gate is about the OPERATION, not one work:
        sweeping those would make the breaker inert exactly when the operation is between firings,
        which is the state the estate is in most of the time.

        Called from the heartbeat beside `sweep_leases`, which does the same job for runs whose work
        went away.
        """
        # A TERMINAL STATUS IS AS GONE AS A DELETED ROW. Law 4 sends status changes through
        # `Work._set`, which sets `status='cancelled'` -- it does not delete the task. So a sweep
        # that asked only "does the row exist" never dropped a cancelled work's gate, and
        # `holon lifecycle gates` listed it forever while a Chair release opened a probe run for work
        # that no longer exists. With round 33's join requiring a READY task, such a gate was also
        # invisible to `gated_task_ids` -- neither enforced nor cleaned. Found by the round-35 review.
        #
        # `failed` IS KEPT: `Work.replan` reopens a failed work BY ID, so its gate is about to matter
        # again. Sweeping it would drop the breaker's memory of the very work the Chair is retrying.
        gone = [r[0] for r in self.conn.execute(
            "SELECT g.subject_key FROM automation_gates g "
            "WHERE g.subject_key LIKE 'work:%' AND ("
            "  NOT EXISTS (SELECT 1 FROM tasks t WHERE t.id = substr(g.subject_key, 6))"
            "  OR EXISTS (SELECT 1 FROM tasks t WHERE t.id = substr(g.subject_key, 6) "
            "             AND t.status IN ('cancelled', 'done')))")]
        for key in gone:
            self.conn.execute("DELETE FROM automation_gates WHERE subject_key=?", (key,))
        # EVERY POPULATION THAT HAS A TABLE, not only `work:`. A gate on a deleted SCHEDULE or a
        # deleted ADOPTED unit was un-sweepable: listed forever, releasable, never enforced. Found
        # by the round-35 review. `template:` is deliberately absent -- a template is a standing
        # operation and its gate is about the operation, not a firing.
        # Each population is checked only if its table exists: a gate table can outlive a schema
        # that never had one, and a sweep that raises on a missing table would stop the heartbeat.
        #
        # THE COLUMN IS PART OF THE IDENTITY, NOT A DETAIL. An `adopted:` key is built from
        # `adopted_automations.UNIT`, because the unit is what survives the kernel re-adopting it --
        # `lifecycle.subject_key_for` says so explicitly and the row id is called "the kernel's
        # bookkeeping" there. Matching that key against `adopted_automations.ID` therefore asked
        # "does a row whose ID equals this unit exist?", which is false for every real row: measured
        # on the live estate, 37 of 37 adopted rows have `id != unit` (id `auto_01M7EVX…`, unit
        # `loo-events-notify.timer`). The sweep would have deleted the gate on EVERY adopted
        # automation on its first heartbeat -- the mechanism R2 exists to provide, removed by the
        # sweep meant to clean it up. Found by the round-40 review, which named it Instance 12 and
        # pointed out that round 38 introduced it.
        for key, table, col, prefix, n in (
                ("schedule", "schedules", "id", "schedule:", 10),
                ("adopted", "adopted_automations", "unit", "adopted:", 9)):
            try:
                rows = self.conn.execute(
                    f"SELECT g.subject_key FROM automation_gates g "
                    f"WHERE g.subject_key LIKE ? AND NOT EXISTS ("
                    f"  SELECT 1 FROM {table} t WHERE t.{col} = substr(g.subject_key, ?))",
                    (prefix + "%", n)).fetchall()
            except sqlite3.OperationalError:
                continue
            for r in rows:
                self.conn.execute("DELETE FROM automation_gates WHERE subject_key=?", (r[0],))
        return len(gone)

    def record_success(self, subject: str, stage: str) -> None:
        """A verified success clears the subject: the gate and the streak both go."""
        self.conn.execute("DELETE FROM automation_gates WHERE subject_key=? AND stage=?", (subject, stage))

    def enter_probing(self, subject: str, stage: str, *, check_passed: bool,
                      check: str | None = None) -> bool:
        """Half-open: release a gated subject to exactly one probe run.

        Refuses unless the subject is gated AND its bound check passed. Time is not a repair, which
        is the whole correction of the old ladder.

        `check` names WHICH check passed. When the gate names one, it must match: a gate that says
        "re-arms when unit.down passes" has not been repaired by unit.up passing, and ignoring the
        name would make the column decorative.
        """
        # STRICT: only a `gated` subject enters probing. A `probing` subject already has a probe in
        # flight, and `release()` -- not this -- is the operator's re-release path for one that
        # never ran. Widening both guards to the same text landed the fix on the wrong method once;
        # each keeps its own rule and its own comment.
        row = self.gate(subject, stage)
        if row is None or row["state"] != "gated":
            return False
        # NO CHECK BOUND, NO AUTOMATIC RE-ARM. `check_id` is the gate's own statement of what has
        # to be repaired. A subject gated with none has made no such statement, and opening it on a
        # passed check that was never named would be a gate that opens on nothing -- the old
        # ladder's failure in new clothing. The Chair's `release()` remains the only path for those.
        if not check_passed:
            return False
        bound = (row["check_id"] or "").strip()
        if not bound:
            return False
        # THE NAME MUST MATCH. A gate that says "re-arms when unit.down passes" has not been
        # repaired by unit.up passing; ignoring the name would make `check_id` decorative in the
        # one place it decides something.
        if check is not None and check != bound:
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=? WHERE subject_key=? AND stage=?",
            (_now(), subject, stage))
        return True

    def release(self, subject: str, stage: str, *, by: str = "chair") -> bool:
        """An operator release: the one way a gate opens without a check passing.

        `probing` is releasable too. A probe that never ran -- work deleted, dispatch crashed before
        it created a run, schedule retired meanwhile -- left the row in a state `is_gated` rejects,
        so the one escape from a gate was unavailable exactly when it was most needed.
        """
        row = self.gate(subject, stage)
        if row is None or row["state"] not in ("gated", "probing"):
            return False
        self.conn.execute(
            "UPDATE automation_gates SET state='probing', probe_at=?, note=coalesce(note,'')||' released by '||? "
            "WHERE subject_key=? AND stage=?", (_now(), by, subject, stage))
        return True

    def record_probe_failure(self, subject: str, stage: str) -> None:
        """A failed probe re-locks WITHOUT refunding the retries already spent.

        Handing the budget back is how a flapping automation gets three more chances every time it
        flaps. The streak is deliberately untouched.
        """
        self.conn.execute(
            "UPDATE automation_gates SET state='gated', probe_at=NULL, gated_at=? "
            "WHERE subject_key=? AND stage=?", (_now(), subject, stage))

# ── the join from a run to its subject ────────────────────────────────────────
#
# The breaker is keyed on what keeps failing, and a run does not know what that is: it knows its
# task, and the task knows its parent work, and the WORK knows whether it is a firing of a recurring
# operation. This is that join, in one place, so the claim path and the recording path cannot
# disagree about which subject a task belongs to.

def subject_for(conn: sqlite3.Connection, task_id: str) -> tuple[str, str] | None:
    """`(subject_key, stage)` for a task, or None when the task has no work to belong to.

    A task whose parent work was created by `_fire_recurring` carries
    `requested_by = 'recurring:<template_task_id>'`. That template id is the STABLE name of the
    operation, which is the whole fix: two firings are two works and one subject.
    """
    row = conn.execute(
        "SELECT t.stage AS stage, w.id AS work_id, w.requested_by AS requested_by "
        "FROM tasks t JOIN tasks w ON w.id = t.parent_id WHERE t.id=?", (task_id,)).fetchone()
    if row is None:
        return None
    stage = row["stage"]
    if not stage:
        return None
    req = row["requested_by"] or ""
    if req.startswith("recurring:"):
        template = req[len("recurring:"):]
        if template:
            return f"template:{template}", stage
    return f"work:{row['work_id']}", stage


def subject_keys_for(conn: sqlite3.Connection, task_id: str) -> list[tuple[str, str]]:
    """Every `(subject_key, stage)` this task's gate can be recorded under.

    THE WRITER MUST MATCH THE READER. `gated_task_ids` excludes a ready task when a gate matches
    EITHER `template:<id>` or `work:<id>`, at ANY stage -- that is what round 33 changed, to stop a
    gate on one stage holding the whole work. But `record_run_outcome` still resolved ONE key and ONE
    stage through `subject_for`, so a successful run cleared `(template:T, t.stage)` and left the
    `(work:w, ...)` or boundary-stage row untouched: the gate never opened, `revert_stale_probes`
    re-locked it fifteen minutes later, and a healthy automation was blocked again. A failed probe
    had the mirror defect -- `is_probing` asked one stage, missed the probe, and let broken work run.

    Found by the round-35 review, which named it the eighth instance of the reader-vs-writer shape
    and pointed out it was introduced by the fix for the seventh. That is the shape's real cost:
    every fix is a new pair of readers and writers to keep in agreement.

    Returns the primary key first, so a caller that wants one has a stable choice.
    """
    row = conn.execute(
        "SELECT t.stage AS stage, w.id AS work_id, w.requested_by AS requested_by "
        "FROM tasks t JOIN tasks w ON w.id = t.parent_id WHERE t.id=?", (task_id,)).fetchone()
    if row is None:
        return []
    req = row["requested_by"] or ""
    keys: list[str] = []
    if req.startswith("recurring:"):
        template = req[len("recurring:"):]
        if template:
            keys.append(f"template:{template}")
    keys.append(f"work:{row['work_id']}")
    # EVERY STAGE THE READER MATCHES, NOT ONLY THIS TASK'S. `gated_task_ids` excludes a ready task
    # when a gate matches its subject at ANY stage, and a gate can sit at a BOUNDARY (`dispatch`,
    # `contract_rubric`, `verification_efficacy`) that is not a task stage at all. Emitting only
    # `t.stage` left two holes the round-40 review named: a probe opened at `execute` was missed by
    # a `plan` task's failure, which then opened a second `retrying` streak beside it; and a
    # boundary-stage gate could not be cleared by a success, so a healthy automation stayed blocked
    # until `revert_stale_probes` re-locked it.
    #
    # `plan` is deliberately included: a plan that fails while execute is being probed is evidence
    # the probe failed. It is NOT included in the success path, where a plan completing says nothing
    # about whether execute worked.
    # EVERY TASK STAGE OF THE WORK, not only this task's. A probe opened at `execute` must be found
    # by a `plan` task that fails while it is in flight -- round 40's Instance 13, where asking only
    # `t.stage` let the failure open a second `retrying` streak beside the live probe.
    stages = [r[0] for r in conn.execute(
        "SELECT stage FROM tasks WHERE parent_id=? AND stage IS NOT NULL AND status='ready'",
        (row["work_id"],))]
    if row["stage"] and row["stage"] not in stages:
        stages.append(row["stage"])
    out: list[tuple[str, str]] = [(k, st) for k in keys for st in stages]
    # The boundaries are where a gate can SIT, so a probe must be looked for there -- but a failure
    # must not be RECORDED at all of them. An execution failure says nothing about the rubric, and
    # gating `contract_rubric` because `execute` failed would stop work for a reason nobody wrote.
    out.extend((k, bnd) for k in keys for bnd in vocab.BREAKER_BOUNDARIES)
    return out


def record_run_outcome(conn: sqlite3.Connection, task_id: str, status: str,
                       failure_class: str | None, check: str | None = None) -> str | None:
    """Feed a finished run to the breaker. Returns the resulting state, or None if not applicable.

    A run that SUCCEEDED clears its subject's streak for that stage -- a verified success is the
    only thing that may reset a breaker, because a run that merely completed without failing is
    exactly what a flapping automation also produces between flaps.

    A run that failed or timed out counts. Both, deliberately: a timeout is a harness stopped at its
    deadline, and the old breaker's `status='failed'` filter made 47 of them invisible.

    `check` names the `[checks.class]` entry whose passing repairs this class of failure, from
    `[breaker] class_checks`. The caller supplies it because this is a module function with no
    instance; the kernel invents nothing, so None is a normal value.
    """
    # EVERY KEY THE READER MATCHES, not the one `subject_for` happens to name first. Round 33
    # widened `gated_task_ids` to two keys and any stage; this writer still resolved one of each, so
    # a success cleared a row that did not exist and left the real gate standing. See
    # `subject_keys_for`.
    subjects = subject_keys_for(conn, task_id)
    if not subjects:
        return None
    # The task's OWN stage, read fresh rather than taken from `subjects[0]`: that list is ordered by
    # the ready-task query, so its first stage is whichever stage the work happens to list first --
    # using it would clear a `plan` gate because `execute` succeeded.
    own = conn.execute("SELECT stage FROM tasks WHERE id=?", (task_id,)).fetchone()
    stage = own["stage"] if own else subjects[0][1]
    key = subjects[0][0]
    b = Breaker(conn)
    if status == "succeeded":
        # A SUCCESS CLEARS THIS TASK'S OWN STAGE, NOT EVERY STAGE AND NOT A BOUNDARY. A plan
        # completing says nothing about whether execute worked, and a task succeeding does not prove
        # a rubric or verification verdict. Clearing broadly here would let one easy stage unlock a
        # gate a hard one is still failing.
        # `stage` is THIS task's own stage -- not `subjects[0][1]`, which is whichever ready stage
        # the query returned first. Clearing at the wrong stage left the gate standing.
        for k in {k for k, _st in subjects}:
            b.record_success(k, stage)
        return "cleared"
    if status not in ("failed", "timeout"):
        return None
    # A FAILED PROBE RE-LOCKS; it does not start a new failure. The two are different events with
    # different correct handling, and routing them through one path cost the gate its repair
    # binding: `record_failure` overwrites `check_id` with the value it was given (None), so a
    # check-bound gate became a gate whose repair nothing could detect, the streak was handed a
    # fresh increment instead of keeping the one already spent, and `probe_at` was left set on a
    # row that was no longer probing.
    # A PROBE MAY BE IN FLIGHT AT ANY OF THE KEYS THIS TASK CAN BE GATED UNDER. Asking only the
    # primary one meant a probe on `work:<id>` or at a boundary stage was missed, `record_failure`
    # opened a NEW `retrying` streak beside it, and the probe row stayed `probing` -- which
    # `gated_task_ids` ignores -- so broken work ran until `revert_stale_probes` caught it.
    probing = [(k, st) for k, st in subjects if b.is_probing(k, st)]
    if probing:
        for k, st in probing:
            b.record_probe_failure(k, st)
        return "re-locked"
    mode, budget = disposition_for("execution", failure_class)
    # `check` is passed IN by the caller, which holds the kernel's config: this is a module function
    # with no instance and no business reading an instance's toml. Passing None is correct for a
    # class no `[breaker] class_checks` entry names, and `record_failure` keeps any binding already
    # on the row.
    # A FAILURE COUNTS AT EVERY KEY BUT ONLY AT THIS TASK'S OWN STAGE. Recording it at a boundary
    # too would gate `contract_rubric` because `execute` failed, which stops work for a reason nobody
    # wrote; the boundaries are in `subjects` so a PROBE can be found there, not so a failure can be
    # filed there.
    out = None
    own = [(k, st) for k, st in subjects if st == stage] or [(key, stage)]
    for k, st in own:
        out = b.record_failure(k, st, mode, retry_after=budget, check_id=check,
                               note=f"{status}: {failure_class or 'unclassified'}")
    return out


def gated_task_ids(conn: sqlite3.Connection) -> list[str]:
    """Ready task ids whose subject is gated, for `claim`'s exclusion list.

    One query, because this runs on every claim: a breaker that costs a per-task round trip is a
    breaker that slows the common path, and L4 of the round that designed it says the common path
    must not pay for the uncommon one.
    """
    # A GATED SUBJECT STOPS THE WHOLE WORK, NOT THE ONE TASK AT ITS STAGE. The join used to require
    # `g.stage = t.stage`, so a gate on `execute` excluded the execute task and left `plan` and
    # `verify` of the same firing claimable -- the gate said "stopped" and two-thirds of the work ran
    # anyway. It also could not match a gate recorded at a BOUNDARY (`dispatch`), because a boundary
    # is not a task stage. Both found by the round-32 review, which noted that round 31 fixed
    # `schedule_gated` and walked past the function the original finding named.
    #
    # One subquery resolves each task to its SUBJECT; the gate test is then on the subject alone.
    sql = (
        "SELECT t.id FROM tasks t "
        "JOIN tasks w ON w.id = t.parent_id "
        "WHERE t.status='ready' AND EXISTS ("
        "  SELECT 1 FROM automation_gates g "
        "  WHERE g.state='gated' AND g.subject_key IN ("
        "    (CASE WHEN w.requested_by LIKE 'recurring:%' "
        "    THEN 'template:' || substr(w.requested_by, 11) "
        "    ELSE 'work:' || w.id END), 'work:' || w.id))"
    )
    return [r[0] for r in conn.execute(sql)]

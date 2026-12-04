"""Plan grades: G0 operation · G1 minor · G2 significant · G3 major · G4 critical/irreversible.

effective grade = max(planner's proposed grade, kernel floor). The floor comes only from
objective signals, so an employee cannot grade its way past the Chair (the Goodhart guard);
the Chair can always regrade.
"""

from __future__ import annotations

import fnmatch
import sqlite3
from pathlib import Path

from holon.core.contract import parse_grade
from holon.core import vocab
from holon.core.vocab import GRADE_NAMES  # noqa: F401  (re-exported for callers)

RISK_FLOOR = {"low": 0, "normal": 1, "high": 3, "irreversible": 4}
DEFAULTS = {"novelty_min_verified": 3, "default_proposed": 2, "sensitive_paths": []}

# Runs a full-lane work costs, measured on the live instance 2026-11-16: 4.74 mean over n=112
# full-lane tasks, max 15; `script` 1.05 and `fast` 1.0. Named once so the decomposition
# multiplier, the contract's `max_items` rationale and any later reader quote the same band.
SESSIONS_PER_WORK = (1, 15)


def class_can_execute(conn: sqlite3.Connection, task_class: str | None) -> bool:
    """Whether this class's pipeline HAS an execute stage at all.

    `verified_in_class` counts verified EXECUTE outputs. For a class whose work never reaches an
    execute stage the count is structurally 0, not low -- and a floor that reads "fewer than N
    verified successes" then becomes a permanent surcharge on work that cannot earn its way out.

    Asked per class rather than read off a list written here, because a second list is a second
    taxonomy that drifts from `vocab`. The evidence is the work itself: any stage of this class
    that is (or was) an execute stage means the class can execute, so novelty is a real judgement
    about it and the floor still applies.
    """
    if not task_class:
        return False
    if conn.execute("SELECT 1 FROM tasks WHERE task_class=? AND stage='execute' LIMIT 1",
                    (task_class,)).fetchone():
        return True
    # NO EXECUTE STAGE YET IS NOT PROOF THE CLASS NEVER EXECUTES. The first work of a
    # class has produced no outputs at all, and exempting it exempted exactly the novel
    # work the floor exists for -- measured 2026-12-04, `task_class='fresh'` floored G0
    # on its first plan. The exemption needs POSITIVE evidence: the class has outputs
    # and still no execute stage (`improvement`'s 331 plan + 206 research outputs, zero
    # execute). A class still finding its feet keeps the floor.
    return not conn.execute(
        "SELECT 1 FROM outputs o JOIN tasks t ON t.id=o.task_id WHERE t.task_class=? "
        "LIMIT 1", (task_class,)).fetchone()


def verified_in_class(conn: sqlite3.Connection, task_class: str | None) -> int:
    if not task_class:
        return 0
    return conn.execute(
        "SELECT count(DISTINCT t.parent_id) FROM outputs o JOIN tasks t ON t.id=o.task_id "
        "WHERE o.kind='execute' AND o.verified=1 AND t.task_class=?", (task_class,)).fetchone()[0]


def complexity_floor(steps: list, floor: int, bump) -> int:
    """What the SHAPE of a piece of work costs, as an objective grade signal.

    The same rules the plan's grade uses, over a list of steps rather than a whole envelope, so
    that a caller which prices its own shape (an operation, whose plan never passes through
    `validate`) reads the one rule instead of restating it. Measured on the live instance
    2026-10-31: one agent run spends ~173K input tokens, and the importable revenue operations
    declare 37.4 agent fires a day. An operation's cost is not a detail of its execution, it is a
    fact about its risk.

    Three rules, cheapest first, so the script lane is untouched:
      * a step that wakes a body raises the floor -- a decision the kernel cannot make for free
      * many steps raise the floor -- the graph a body must get right, not one call
      * a single script step raises nothing -- the lane the organization runs unattended
    """
    if not steps:
        return floor
    agents = sum(1 for s in steps if str(s.get("kind") or "") == "agent")
    branches = sum(1 for s in steps if str(s.get("kind") or "").startswith("branch"))
    if branches and agents:
        bump(3, f"an operation that can escalate from {branches} branch(es) to {agents} agent "
                f"step(s) must be checked, not trusted: floor G3")
        return 3
    if agents:
        bump(2, f"{agents} agent step(s) wake a body (measured {vocab.BODY_RUN_INPUT_TOKENS} a run): "
                f"floor G2")
        return 2
    if len(steps) >= 5:
        bump(2, f"a {len(steps)}-step operation is a graph, not one call: floor G2")
        return 2
    return floor


def _complexity_floor(env: dict, floor: int, bump) -> int:
    """The operation's own shape, as an objective grade signal.

    The floor already read risk, reach, artifacts and class novelty -- everything about what the
    work touches. It read nothing about what the work COSTS, so a seven-step operation that wakes
    six bodies a day and a one-line script graded identically. That is the signal this adds, and
    it is the one the Chair's objective (lead generation on a token budget) makes load-bearing.

    Measured on the live instance 2026-10-31: one agent run spends ~173K input tokens; the
    importable revenue operations declare 37.4 agent fires a day. An operation's cost is not a
    detail of its execution, it is a fact about its risk.

    The rules themselves live in `complexity_floor`, because an operation's steps never pass
    through `validate` (its plan is written by the kernel) and a second copy of the rule would
    be a second owner of the price.
    """
    steps = env.get("steps")
    if not (steps and isinstance(steps, (list, tuple))):
        return floor
    return complexity_floor([s for s in steps if isinstance(s, dict)], floor, bump)


def in_pilot_dept(conn: sqlite3.Connection, task: dict, cfg: dict | None) -> str | None:
    """The slug of the task's department when it is a `[pilot]` department, else None.

    Extracted because two rules need the answer and they are 70 lines apart: the outside-reach
    escalation and the external-effects escalation. Both must agree, or a pilot department can be
    caught by one and missed by the other -- which is exactly what happened: external effects
    bumped to G2 while the pilot rule tested `floor >= 3`.
    """
    full = cfg or {}
    pilot = (full.get("pilot") or {}).get("depts") or []
    if not pilot or not task.get("dept_id"):
        return None
    r = conn.execute("SELECT slug FROM departments WHERE id=?", (task["dept_id"],)).fetchone()
    return r["slug"] if r and r["slug"] in pilot else None


def grade_plan(conn: sqlite3.Connection, task: dict, env: dict, cfg: dict | None = None,
                 reach: list[str] | None = None, read_only_reach: list[str] | None = None) -> dict:
    """`reach`: the department's writable scope roots ([scope] in holon.toml). Writes there count as
    in bounds; writes beyond the workdir and the reach of a department that has one go to the Chair (G3).
    `read_only_reach`: roots the department may only read (pooled units, U2) — a write into one is
    work for the unit's owner (msg request), floored at G3 with that reason.
    In a `[pilot]` department, anything the floor puts at G3 (outside reach) is the Chair's call:
    floor G4 — the standing rule "pilot work never sends outreach" as a grade floor, not a hope."""
    full = cfg or {}
    cfg = {**DEFAULTS, **(full.get("grading", {}))}
    floor, reasons = RISK_FLOOR.get(task.get("risk") or "normal", 1), []
    reasons.append(f"risk={task.get('risk')}: floor G{floor}")

    def bump(g: int, why: str) -> None:
        nonlocal floor
        if g > floor:
            floor = g
            reasons.append(why)

    if env.get("kind") == "decompose":
        bump(2, "decomposition creates new work across the organization: floor G2")
        # The multiplier, in the approver's own reasons. A decomposition is the one result that
        # creates work the kernel has not priced yet: every child that names no lane becomes a full
        # pipeline, so the plan's own size is the projected bill. Measured live: 923 of 944 works
        # run `full`, and no budget bound is on by default, so the number the approver needs is the
        # one thing nothing told them.
        #
        # SESSIONS_PER_WORK is MEASURED, not assumed (2026-11-16). The figure here used to be a
        # bare `* 6` beside a comment claiming "2-6 each" -- three sites quoting one number, none
        # deriving it. Read off the live instance instead: `full`-lane tasks average 4.74 runs each
        # (n=112, max 15); `script` averages 1.05 and `fast` 1.0. So the honest band is 1 to 15 with
        # a mean near 5, and stating only the top of it told the approver every decomposition costs
        # six sessions per child when the typical one costs about five and the floor is one. Both
        # bounds are named now, because an approval that shows only a ceiling reads as a worst case
        # and hides the case that will actually happen.
        kids = [c for c in (env.get("children") or []) if isinstance(c, dict)]
        if kids:
            scripts = sum(1 for c in kids if c.get("lane") == "script" and (c.get("command") or "").strip())
            bodies = len(kids) - scripts
            lo, hi = SESSIONS_PER_WORK
            reasons.append(f"{len(kids)} children: {scripts} script (no body) and {bodies} body-waking "
                           f"({bodies * lo} to {bodies * hi} sessions, measured {lo}-{hi} per full-lane "
                           f"work on the live instance) -- the multiplier this approval buys")
    if env.get("external_effects"):
        # G2 -- AND G4 IN A PILOT DEPARTMENT. This bumped to G2 alone, and the pilot rule below
        # tests `floor >= 3`, so a pilot department whose plan had external effects landed at G2.
        # Once HODs hold G2 (the four-tier hierarchy) the head could sign their own outreach, which
        # is what the standing rule above forbids: "pilot work never sends outreach", as a grade
        # floor rather than a hope. Found by the round-149 context-pack review (R2.2), which read
        # the two rules against each other rather than one at a time.
        bump(2, f"external effects {env['external_effects'][:3]}: floor G2")
        _pilot = in_pilot_dept(conn, task, full)
        if _pilot:
            bump(4, f"external effects in pilot department '{_pilot}': the Chair's call (G4)")
    workdir = Path(task["workdir"]).expanduser().resolve() if task.get("workdir") else None
    roots = [Path(r).expanduser().resolve() for r in reach or []]
    read_roots = [Path(r).expanduser().resolve() for r in read_only_reach or []]
    # The approver read a LIST of what the command may write. For a script that list is the
    # approval's boundary -- and it was never compared with what the command actually wrote:
    # `declared_writes` was passed into this function by the lane check and had NO reader at all
    # (grep: one hit, the call site). So an approval that named one file did not stop the command
    # writing another, and the approver's list was decoration. A measured write that is not on
    # the list -- and the list is not empty, or every script would breach on its first file --
    # is a write the approval did not name.
    declared = []
    if task.get("lane") == "script":
        declared = [Path(d).expanduser().resolve() for d in (env.get("declared_writes") or [])
                    if isinstance(d, str) and d.strip() and "://" not in d]
    for w in env.get("writes") or []:
        if isinstance(w, str) and w.startswith("skill:"):
            bump(2, f"changes how the department works ({w}): floor G2")
            continue
        if not isinstance(w, str) or "://" in w:
            continue
        p = Path(w).expanduser()
        if p.is_absolute() and any(p.resolve().is_relative_to(r) for r in read_roots):
            bump(3, f"writes a pooled unit ({w}: work for its owner — msg request): floor G3")
        inside = p.is_absolute() and any(p.resolve().is_relative_to(r) for r in ([workdir] if workdir else []) + roots)
        if p.is_absolute() and not inside:
            if roots:
                bump(3, f"writes outside the department's scope ({w}): floor G3")
            elif task.get("lane") == "script":
                # A SCRIPT's price is static analysis of the command's WORDS; a measured write
                # outside its workdir is the FACT the words missed. On the body lane this rule
                # bumps to G2, and a script's own floor is ALREADY G2 -- so the bump landed on the
                # floor it was already at and the measurement changed nothing. Measured 2026-11-13:
                # a G2 command wrote outside its workdir, the write was measured, and the work
                # closed `done` with no breach: the cheap path could write anywhere, unattended,
                # and the record said it was fine.
                bump(3, f"a measured write outside the task workdir ({w}): floor G3 -- the price "
                       "reads the command's words, the measurement is what it did")
            else:
                bump(2, f"writes outside the task workdir ({w}): floor G2")
        # A DIRECTORY is not a file the approval failed to name: the scan reports a container
        # when a file was created and removed inside it (the container is the only trace), and a
        # container can never be on a list of files. Without this, a command that wrote and
        # deleted a file in its own workdir -- with any write declared at all -- breached.
        if declared and p.is_absolute() and not p.is_dir() \
                and not any(p.resolve() == d for d in declared):
            bump(3, f"writes a file the approval did not name ({w}): floor G3 -- the approver "
                   "read the list, and the command wrote outside it")
        for pattern in cfg["sensitive_paths"]:
            if fnmatch.fnmatch(str(p), pattern) or fnmatch.fnmatch(w, pattern):
                bump(3, f"writes a sensitive path ({w} ~ {pattern}): floor G3")
    # `artifacts` is the durable record a result leaves behind: a pointer outside the
    # workdir and the reach names something the organization cannot get back, so it raises
    # the floor exactly as a write does. `writes` had this since the trust boundary was
    # built; `artifacts` had no reader at all (A6), so a result claiming a durable artifact
    # beyond its department graded as operation.
    for a in env.get("artifacts") or []:
        if not isinstance(a, str) or "://" in a:
            continue
        p = Path(a).expanduser()
        if not p.is_absolute():
            continue
        if any(p.resolve().is_relative_to(r) for r in read_roots):
            bump(3, f"leaves an artifact in a pooled unit ({a}: work for its owner — msg request): floor G3")
        inside = any(p.resolve().is_relative_to(r) for r in ([workdir] if workdir else []) + roots)
        if not inside:
            # THE MESSAGE MUST NAME THE GRADE THE BUMP ACTUALLY SET. This read
            # `bump(2 if not roots else 3, "...: floor G2")` -- so a department WITH a reach sent
            # the plan to G3 while the reason printed beside it said "floor G2". R2.5 of the
            # round-149 Hydrogen review named it; the effect is that the one sentence an approver
            # reads to decide whether to sign contradicts the grade they are signing, and the
            # contradiction is invisible unless the two are compared.
            bump(2 if not roots else 3,
                 f"leaves an artifact outside the task workdir ({a}): "
                 f"floor G{3 if roots else 2}")
    # THE FLOOR READS "NO VERIFIED SUCCESSES", NOT "NO SUCCESSES AT ALL". A class whose pipeline
    # has no execute stage scores zero by construction, so firing here is a permanent surcharge,
    # not a judgement that the work is novel. A class that CAN execute and has a thin record
    # still gets the floor, unchanged.
    if task.get("task_class") and class_can_execute(conn, task["task_class"]) \
            and verified_in_class(conn, task["task_class"]) < int(cfg["novelty_min_verified"]):
        bump(2, f"task class '{task['task_class']}' has fewer than {cfg['novelty_min_verified']} verified "
                "successes (novel work): floor G2")
    elif not task.get("task_class"):
        bump(2, "unclassified task (no track record to trust): floor G2")
    _pilot = in_pilot_dept(conn, task, full)
    if _pilot and floor >= 3:
        bump(4, f"pilot department '{_pilot}': outside-reach (G3) is the Chair's call (G4)")
    floor = _complexity_floor(env, floor, bump)
    proposed = parse_grade(env.get("grade"))
    effective = max(floor, proposed if proposed is not None else int(cfg["default_proposed"]))
    if proposed is not None and proposed < floor:
        reasons.append(f"planner proposed G{proposed}, raised to the floor")
    return {"proposed": proposed, "floor": floor, "grade": effective, "reasons": reasons}

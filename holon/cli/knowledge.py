"""`holon` knowledge (memory, variation, census, manifest, migration) commands.

Split from holon/cli.py on 2026-12-04 (plan row W1-3): the single 5,775-line
module became a package so each domain's commands live beside each other.
The plumbing (registry, output, idempotency, human rows) stays in `_core`;
only the names this domain actually uses are imported.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from holon import __version__
from holon.core import vocab
from holon.core.paths import Home, HomeNotSet

from holon.cli._core import AS, _out, _text_arg, arg, command, manifest

# ── knowledge ─────────────────────────────────────────────────────────────
@command("migrate", "chair", "apply pending schema migrations explicitly, snapshotting first",
         arg("--to", metavar="DB", choices=["work", "memory", "both"], default="both",
             help="which database to migrate (default: both)"),
         arg("--yes", action="store_true",
             help="apply without the pre-migration snapshot prompt (NOT recommended: the snapshot "
                  "is the only way back if a migration is wrong)"))
def cmd_migrate(args, k):
    """R7: a schema change is a deliberate act, not a side effect of opening a database.

    `Kernel.__init__` used to call `db.migrate` on every construction, so any writable process
    that opened an instance upgraded it. MEASURED 2026-11-18: migration 0032 rode in before its
    `vocab.py` update, and every kernel call broke for hours -- `RuntimeError: this instance was
    migrated by a newer Holon`. Nothing had asked for the migration; opening the database was
    the request.

    The pre-migration snapshot is not optional ceremony. A migration is a one-way door on the
    data, and until the snapshot exists there is no door back at all.
    """
    from holon.core import db
    from holon.integrity import backup as backup_mod
    home = k.home
    targets = {"work": [(k.wconn, "work", home.work_db)],
               "memory": [(k.mconn, "memory", home.memory_db)]}
    todo = []
    for key, entries in targets.items():
        if args.to not in ("both", key):
            continue
        for conn, name, path in entries:
            pending = db.pending(conn, name)
            if pending:
                todo.append((conn, name, path, pending))

    # multi_repo: every venture/service shard carries the same `work` schema and
    # `KernelPool` opens them all writable — a shard left behind is a SchemaBehind
    # crash for the whole daemon (measured 2026-12-20: 0049 applied to holding.db
    # only, supervisor crash-looped on the first venture shard). `migrate` covers
    # the fleet, not just the holding shard.
    shard_conns = []
    if args.to in ("both", "work"):
        from holon.core.topology import layout_mode
        if layout_mode(home.root) == "multi_repo":
            from holon.execution.pool import _discover_shards
            holding = Path(home.work_db).resolve()
            for shard_id, db_path in _discover_shards(home.root):
                if not db_path.is_file() or db_path.resolve() == holding:
                    continue
                conn = db.connect(db_path, readonly=False)
                shard_conns.append((conn, shard_id, db_path))
                pending = db.pending(conn, "work")
                if pending:
                    todo.append((conn, "work", db_path, pending))
    try:
        _migrate_apply(args, k, home, backup_mod, db, todo)
    finally:
        for conn, _sid, _p in shard_conns:
            try:
                conn.close()
            except Exception:
                pass


def _migrate_apply(args, k, home, backup_mod, db, todo) -> None:
    if not todo:
        print("nothing to migrate: every shipped migration is applied")
        return
    for conn, name, path, pending in todo:
        print(f"{name} {path}: {len(pending)} pending -- {', '.join(pending)}")
    snap = None
    if not args.yes:
        dest = home.root / "backups"
        snap = backup_mod.backup(k, str(dest))
        print(f"snapshot: {snap.get('dest') or snap}")
    else:
        print("WARNING: --yes skips the snapshot; a wrong migration is then unrecoverable")
    for conn, name, path, pending in todo:
        applied = db.migrate(conn, name)
        print(f"{name} {path}: applied {', '.join(applied) if applied else '(nothing)'}")
    if snap:
        print(f"rollback if needed: holon restore {snap.get('dest') or ''}")

@command("memory add", "employee", "add to institutional memory",
         AS, arg("--scope", required=True, help="emp:<id> | dept:<slug> | org | <project ref> | class:<name>"),
         arg("--kind", required=True, choices=list(vocab.MEMORY_KINDS)), arg("--content", required=True, text=True),
         arg("--provenance"), arg("--confidence", default="medium", choices=list(vocab.CONFIDENCE)),
         arg("--pin", action="store_true"),
         arg("--literal", action="store_true", help="the content is literal text: a runtime relaying it must not "
             "let '@path' or '-' choose a file"))
def cmd_memory_add(args, k):
    p = args.principal
    if p.kind == "employee":
        me = k.org.employee(p.employee_id)
        if args.scope.startswith("emp:") and args.scope != f"emp:{me['id']}":
            raise PermissionError("employees write only their own emp: scope")
        if args.scope.startswith("dept:") and args.scope != f"dept:{me['dept']}":
            raise PermissionError("employees write only their own department's scope")
        if args.scope == "org" or args.pin:
            raise PermissionError("org-scope and pinned memory are the Chair's (promotion does the rest)")
        # R-0, the shared-scope fence: cross-cutting scopes reach work the writer does not own, and
        # steering kinds there read as binding law for every covering run — so an employee may
        # contribute non-steering knowledge only to a class their department performs, and steering
        # kinds (constraint/decision/preference) reach shared scopes only through consolidation,
        # a plan review, or the Chair. (emp:/dept:/org were decided above.)
        shared = args.scope.startswith("class:") or (":" in args.scope and not args.scope.startswith(("emp:", "dept:")))
        if shared and args.kind in vocab.STEERING_KINDS:
            raise PermissionError("steering kinds reach shared scopes only through consolidation or the Chair")
        if shared and args.scope.startswith("class:"):
            classes = {r[0] for r in k.wconn.execute(
                "SELECT DISTINCT task_class FROM tasks WHERE dept_id=(SELECT id FROM departments WHERE slug=?)"
                " AND task_class IS NOT NULL", (me["dept"],))}
            if args.scope[len("class:"):] not in classes:
                raise PermissionError("employees contribute to a class scope only for classes their department performs")
        if shared and not args.scope.startswith("class:"):
            # a project ref: only the scope of work in the writer's own department
            own = k.wconn.execute("SELECT 1 FROM tasks WHERE project_ref=? AND dept_id=(SELECT id FROM departments"
                                  " WHERE slug=?)", (args.scope, me["dept"])).fetchone()
            if not own:
                raise PermissionError("employees write project scopes only for work their department owns")
    it = k.memory.add_item(args.scope, args.kind, args.content if args.literal else _text_arg(args.content),
                           args.provenance or p.actor, confidence=args.confidence, pinned=args.pin)
    _out(args, it, f"{it['id']} {it['action']}")

def _department_classes(k, dept_slug: str) -> set[str]:
    """The task classes a department performs. One query, two callers -- it was inline in the write
    fence and would otherwise have been restated here for the read fence."""
    return {r[0] for r in k.wconn.execute(
        "SELECT DISTINCT task_class FROM tasks WHERE dept_id=(SELECT id FROM departments WHERE slug=?)"
        " AND task_class IS NOT NULL", (dept_slug,))}

def _read_scopes(k, args) -> list[str] | None:
    """The scopes this caller may READ, or None for an unfenced principal (the Chair).

    The write side has been fenced since R-0; the read side was not, so `memory search` with no
    `--scope` returned another department's `constraint` rows -- its binding law -- to anyone who
    asked. An employee reads its own `emp:`, its department's `dept:`, the whole org's `org`, and
    the `class:` scopes its department performs.
    """
    p = args.principal
    if p.kind != "employee":
        return None
    me = k.org.employee(p.employee_id)
    return ([f"emp:{me['id']}", f"dept:{me['dept']}", "org"]
            + [f"class:{c}" for c in sorted(_department_classes(k, me["dept"]))])

def _fenced(items: list[dict], scopes: list[str] | None) -> list[dict]:
    """The read rule, and it is the BUNDLE's rule imported rather than restated (M-6).

    Readable = your scopes, OR a transferable kind. Steering kinds (constraint/decision/preference)
    are one department's binding law and stay behind the fence; a `fact` is context and crosses.
    """
    if scopes is None:
        return items
    from holon.capabilities.context import TRANSFERABLE_KINDS

    return [i for i in items if i["scope"] in scopes or i["kind"] in TRANSFERABLE_KINDS]

@command("memory search", "any", "search institutional memory", arg("query"), arg("--scope"),
         arg("--limit", type=int, default=10), mutates=False)
def cmd_memory_search(args, k):
    scopes = _read_scopes(k, args)
    if args.scope and scopes is not None and args.scope not in scopes:
        raise PermissionError(
            f"scope {args.scope!r} is not one you may read; yours are {', '.join(scopes)}")
    items = _fenced(
        k.memory.search(args.query, scopes=[args.scope] if args.scope else None, limit=args.limit),
        scopes)
    _out(args, items, "\n".join(
        f"{i['id']}  [{i['scope']}/{i['kind']}] {i['content']} (confidence: {i['confidence']}"
        + (f"; provenance: {i['provenance']}" if i.get("provenance") else "") + ")"
        for i in items) or "no matches")

@command("memory episodes", "any", "search past run digests for problems like this", arg("query"),
          arg("--scope"), arg("--limit", type=int, default=10), mutates=False)
def cmd_memory_episodes(args, k):
    scopes = _read_scopes(k, args)
    if args.scope and scopes is not None and args.scope not in scopes:
        raise PermissionError(
            f"scope {args.scope!r} is not one you may read; yours are {', '.join(scopes)}")
    eps = k.memory.search_episodes(args.query, scopes=[args.scope] if args.scope else None, limit=args.limit)
    if scopes is not None:
        eps = [e for e in eps if e["scope"] in scopes]
    _out(args, eps, "\n".join(
        f"{e['ts'][:16]}  [{e['scope']}] {e['outcome'] or e['scope']} — {e['digest']}"
        + (f" (task:{e['task_id']})" if e.get("task_id") else "") for e in eps) or "no matches")

@command("census", "any", "the tree and the instance read as CLASSES, with what each holds",
         arg("--scope", choices=["repo", "instance"], default="repo",
             help="repo = the Record Manifest's classes against disk; instance = the instance root"),
         arg("--check", action="store_true",
             help="exit non-zero when a declared class has nothing on disk, or a stray db sits at the instance root"),
         arg("--prune", action="store_true",
             help="with --scope instance: drop the older holon.toml backups, newest-N (the live config is never touched)"))
def cmd_census(args, k):
    # G1 and G8. 141 docs, 96 tools/ files and 112 design records, none inventoried; and an 8 KB
    # stray work.db at the instance root beside fifteen config backups, invisible to every gate.
    # The Manifest is the declaration, this is the fact, and the distance between them is the finding.
    from holon.integrity import census

    rows = census.instance(k) if args.scope == "instance" else census.repo(k)
    _out(args, rows, "\n".join(
        (f"{r['class']}: {r['found']}" + (f" ({r['bytes']} bytes)" if r.get("bytes") else "")
         + ("" if r.get("declared", True) else "  [undeclared]")
         + (f"  <- {r['detail'][:3]}" if r.get("detail") else "")) for r in rows)
        or "nothing is there")
    if args.prune:
        removed = census.prune(k)
        _out(args, {"pruned": removed}, "\n".join(
            f"removed {r['path']} ({r['bytes']} bytes)" for r in removed)
            or "nothing to prune")
    if args.check:
        problems = census.check(k, args.scope)
        if problems:
            raise SystemExit("census: " + "; ".join(problems))

@command("manifest list", "any", "the record manifest: one row per artifact class, and what each is owed",
         arg("--owed", action="store_true", help="only classes whose expiry condition is still owed"))
def cmd_manifest_list(args, k):
    # Item #3 of docs/design/2026-11-18-the-two-drives-in-tandem.md. The object exists to be READ by
    # both drives: Agape needs to know what it is watching, Eros needs to know what it has already
    # added before adding more. Until this command the module's only caller was a test.
    from holon.execution import manifest

    rows = manifest.owed(k) if args.owed else manifest.rows(k)
    # The census first (audit finding 6): `manifest.census()` was a derived summary with no caller,
    # and it is the one number a reader wants before the rows -- how many classes, in which state.
    c = manifest.census(k)
    tally = "  ".join(f"{state}={n}" for state, n in c.items() if state != "classes")
    body = [f"{r['class']}  carrier={r['carrier']}  consumer={r['consumer']}"
            f"  fitness={r['fitness'] or 'UNDECLARED'}  expiry={r['expiry'] or '-'}"
            f"  census={r.get('census_state') or '-'}" for r in rows]
    if not body and args.owed:
        body = ["every declared class has an expiry condition"]
    _out(args, rows, "\n".join([f"census: {c['classes']} class(es)  {tally}"] + body))

@command("manifest declare", "chair",
         "declare an artifact class (Branch E's move): the birth creates Agape's surveillance for it",
         arg("class_name"), arg("--carrier", required=True), arg("--owner", required=True),
         arg("--consumer", required=True), arg("--surface", required=True),
         arg("--fitness", default=None,
             help="the evidence a retention claim rests on, or 'none' for no evidence yet"))
def cmd_manifest_declare(args, k):
    # The actor is the Chair and not an employee on purpose: declaring a class adds permanent surface
    # that Agape must watch for as long as it exists. That is an architecture act, which is the one
    # thing the standing ruling reserves for the Chair -- the system operates its own routines, and
    # this is not a routine.
    from holon.core import vocab
    from holon.execution import manifest

    fitness = args.fitness if args.fitness else None
    if fitness and fitness != vocab.MANIFEST_FITNESS_NONE:
        pass
    row = manifest.declare(k, args.class_name, carrier=args.carrier, owner=args.owner,
                           consumer=args.consumer, surface=args.surface, fitness=fitness)
    _out(args, {"manifest": row},
         f"{row['class']} declared; Agape is already watching it "
         f"(census={row.get('census_state') or 'expiry_owed'})")

@command("manifest set-expiry", "chair",
         "Branch I's move: the condition under which this class is retired (blank to withdraw it "
         "and return the class to Branch I's queue)",
         arg("class_name"), arg("--condition", default=None,
                                help="the condition; pass '' to withdraw it and return the class to Branch I's queue"))
def cmd_manifest_set_expiry(args, k):
    # B8/drives-round: Branch I's writer existed with zero callers. `set_expiry` and
    # `set_supersedes` were complete, refused the other branch's fields correctly, and no command
    # reached either -- so `manifest review` printed the classes owed an expiry and nothing could
    # satisfy them. A reader with no writer is the defect class this audit keeps finding.
    #
    # The actor is the Chair, as with `declare`: deciding when an artifact class retires is an
    # architecture act, not a routine the system runs on itself.
    from holon.execution import manifest

    row = manifest.set_expiry(k, args.class_name, expiry=args.condition)
    said = row.get("expiry") or "withdrawn; back in Branch I's queue"
    _out(args, {"manifest": row}, f"{row['class']}: expiry {said}")

@command("manifest set-supersedes", "chair",
         "Branch I's other move: the class this one replaces (blank to withdraw the supersession)",
         arg("class_name"), arg("--replaces", default=None,
                                help="the class this one supersedes, or '' to withdraw"))
def cmd_manifest_set_supersedes(args, k):
    from holon.execution import manifest

    row = manifest.set_supersedes(k, args.class_name, supersedes=args.replaces)
    _out(args, {"manifest": row},
         f"{row['class']}: supersedes {row.get('supersedes') or '(nothing)'}")

@command("manifest review", "chair", "what the manifest is still owed: classes with no expiry condition",
         arg("--limit", type=int, default=50, help="rows to show"))
def cmd_manifest_review(args, k):
    # The reader for `manifest_surveillance.census_state = 'expiry_owed'`. A writer with no reader is
    # the defect this audit keeps finding, so the census state gets a door in the same batch as the
    # class that writes it.
    from holon.execution import manifest

    owed = manifest.owed(k)[:args.limit]
    _out(args, owed, "\n".join(
        f"{r['class']}: no expiry condition set (carrier={r['carrier']})" for r in owed)
        or "every declared class has an expiry condition")

@command("variation reading", "any",
         "what the ledger holds and what the intake could not read (the sensor's own failure modes)",
         arg("--limit", type=int, default=200, help="rows to show in each list"))
def cmd_variation_reading(args, k):
    """THE READ SURFACE FOR A READER THAT HAD NONE.

    `variation.readers.reading(k)` returns the ledger's counts AND the `unmeasured` list -- "each
    entry names a source and why it has no number, so a reader can tell an empty ledger from a blind
    sensor". Its only callers were tests: the census across `holon/`, `tests/` and `adapters/`
    returned the module and the suite, and no surface. It was also the last remaining production path
    that pays `collect()`'s capability-root walk -- measured 0.861 s against `brief()`'s 0.004 s.

    THE ROW IS WIRING RATHER THAN DELETING, BECAUSE ROUND 310 MEASURED WHY. The exploration-debt
    reading was wrong in BOTH directions for eight days and nothing said so: 390 rows no source
    stated any more, 655 stated today that were never recorded, and two of six sources that had
    never once produced a row. The one reader that could have named the blind sources was the one
    with no surface. Deleting it would have removed the only place the sensor's blindness could be
    SEEN -- the estate could not ask whether its debt number was measured or guessed.

    `unmeasured` comes LAST in the text output deliberately: it is the line that says whether the
    numbers above it are evidence.
    """
    from holon.execution import variation
    got = variation.reading(k)
    text = "\n".join(
        [f"stated shortfalls   {got['shortfalls']} ({got['unexperimented']} with no experiment)",
         f"variations          {got['variations']}"
         f"  (assayed {got['assayed']}, retained {got['retained']}, "
         f"grafted {got['grafted']}, reverted {got['reverted']})",
         f"sources read        {got['sources_read']}"])
    blind = got["unmeasured"]
    text += "\n" + (f"UNMEASURED          {len(blind)}"
                    f"{' (the numbers above are NOT evidence for these)' if blind else ''}")
    for u in blind[:args.limit]:
        text += f"\n  - {u['source']}: {u.get('reason') or u.get('state') or 'no reason given'}"
    _out(args, got, text)

@command("variation list", "any", "Branch E's ledger: stated shortfalls, and what was tried against them",
         arg("--shortfall", metavar="KEY", help="one shortfall's variations"),
         arg("--state", choices=list(vocab.DIFFERENTIA_STATES), help="only variations in this state"),
         arg("--limit", type=int, default=50, help="rows to show"))
def cmd_variation_list(args, k):
    # Item #5 of docs/design/2026-11-18-the-two-drives-in-tandem.md. The intake loop writes this
    # ledger on every heartbeat; until this command nothing could read it, which is the defect this
    # audit keeps finding one layer up -- a writer with no reader is a fixture.
    from holon.execution import variation

    rows = [r for r in variation.ledger(k, args.shortfall) if not args.state or r["state"] == args.state]
    lines = []
    for r in rows[:args.limit]:
        lines.append(f"{r['id']}. [{r['state']}] {r['dimension']} -> {r['surface']}"
                     f"  cost={'unpriced' if r['cost'] is None else r['cost']}"
                     f"  successes={r['successes']}")
        for a in r["assays"][-1:]:
            lines.append(f"   {a['metric']} {a['before_value']} -> {a['after_value']} "
                         f"(n={a['before_n']}/{a['after_n']})"
                         + ("" if a["complete"] else f"  INCOMPLETE: {a['reason']}"))
    _out(args, rows[:args.limit], "\n".join(lines) or "nothing has been tried yet")

@command("variation assay", "any", "measure fitness before and after one variation (the Assay)",
         arg("id", type=int, metavar="VARIATION_ID"),
         arg("--metric", choices=list(vocab.ASSAY_METRICS), default=vocab.ASSAY_DEFAULT_METRIC),
         arg("--days", type=int, default=None, help="each window's length (default: 30)"))
def cmd_variation_assay(args, k):
    # The terminal step, callable: the loop measures a variation once when its experiment closes,
    # and this is a reader's way to re-measure after the after-window has filled.
    from holon.execution import variation

    a = variation.assay(k, args.id, metric=args.metric, days=args.days)
    _out(args, a, "" if a["complete"] else
         f"NOT COMPLETE: {a['reason']} (min_samples={a['min_samples']})")

@command("variation retain", "chair",
         "retain a variation (gate: nothing is retained without a complete assay)",
         arg("id", type=int, metavar="VARIATION_ID"), arg("--class", dest="cls", required=True),
         arg("--carrier", required=True), arg("--consumer", required=True),
         arg("--owner", default=None), arg("--surface", default=None))
def cmd_variation_retain(args, k):
    # The first gate, and the edge into the Record Manifest: retention DECLARES the variation as a
    # class with the assay as its fitness, which is what opens Branch I's census row and expiry
    # condition. The Chair's call, for the same reason `manifest declare` is -- a retained variation
    # adds permanent surface that integrity must watch for as long as it exists.
    from holon.execution import variation

    row = variation.retain(k, args.id, cls=args.cls, carrier=args.carrier,
                           consumer=args.consumer, owner=args.owner, surface=args.surface)
    _out(args, {"variation": row},
         f"{row['id']} retained as {row['manifest_class']}; Agape is already watching it")

@command("variation promote", "chair",
         "graft a retained variation onto the ladder (gates: N successes past a skill, and a reversal)",
         arg("id", type=int, metavar="VARIATION_ID"),
         arg("rung", choices=list(vocab.PROMOTION_RUNGS)),
         arg("--revert", required=True,
             help="how to undo this graft -- the command, or the change, that puts the previous state back"))
def cmd_variation_promote(args, k):
    # Gates 2 and 3 in one call, because they are one act: a graft is a promotion, and a promotion
    # with no recorded reversal is refused before it is written rather than audited afterwards.
    from holon.execution import variation

    row = variation.promote(k, args.id, args.rung, revert=args.revert)
    _out(args, {"variation": row},
         f"{row['id']} grafted at rung {row['rung']}: {row['surface']}. Undo: {row['revert']}")

@command("variation revert", "chair", "undo a graft, using the reversal it recorded",
         arg("id", type=int, metavar="VARIATION_ID"))
def cmd_variation_revert(args, k):
    from holon.execution import variation

    row = variation.revert_graft(k, args.id)
    _out(args, {"variation": row},
         f"{row['id']} reverted from {row['rung']}. Undo was: {row['revert']}")

@command("variation retire", "chair",
         "retire a stated shortfall: its breach is fixed, so it is no longer exploration debt",
         arg("key", metavar="KEY", help="the shortfall's key (`holon variation list` shows them)"),
         arg("--why", default=None, help="what fixed it -- travels with the audit event"))
def cmd_variation_retire(args, k):
    """THE DOOR THE ONLY WRITER LACKED.

    `variation.retire` is the sole writer of a shortfall's `retired` state, and until this command
    no path reached it: the census of `variation.retire` across `holon/`, `tests/` and `adapters/`
    returned the test and nothing else. So the state was unreachable in production, a shortfall
    whose breach had been fixed stayed `open` forever, `record` bumped its `occurrences` on every
    cadence tick, and `unexperimented` counted it as permanent debt. MEASURED LIVE 2026-11-25: 582
    stated shortfalls, 0 experiments, and no state any of them could leave.

    A Chair call, like every other gate in this family: retiring says the breach is GONE, and a body
    must not be able to retire its own stated gap.
    """
    from holon.execution import variation

    row = variation.retire(k, args.key, why=args.why or "")
    _out(args, {"shortfall": row},
         f"{args.key} retired{': ' + args.why if args.why else ''}. "
         f"`variation list --state retired` shows it; a later restatement reopens it as NEW debt")

@command("memory review", "chair", "what memory is due for review: decaying items past their review date",
         arg("--limit", type=int, default=50, help="rows to show, oldest first"))
def cmd_memory_review(args, k):
    # R2: M-7 shipped the writer and not the reader. `[memory] review_days` writes `items.review_by`
    # on every fact and open question, and until this command nothing read it — so the organisation
    # could say "this may be stale" and had no way to ask which ones are. Reporting only: retiring
    # an item is `memory retire`, a Chair call, because an aged fact is a candidate and not a
    # scheduled deletion.
    due = k.memory.due_for_review(args.limit)
    window = int(k.config["memory"].get("review_days", 0) or 0)
    _out(args, due, "\n".join(
        f"{i['review_by'][:10]}  [{i['scope']}] {i['kind']}: {i['content'][:160]}"
        + (f" (mem:{i['id']}; used {i['uses']}x)" ) for i in due)
        or (f"nothing is due for review (review_days={window}"
            + (", nothing is decaying" if window <= 0 else "") + ")"))

@command("memory pin", "chair", "pin an item (every run in its scope sees it)", arg("item_id"))
def cmd_memory_pin(args, k):
    it = k.memory.set_pinned(args.item_id, True)
    _out(args, it, f"{it['id']} pinned")

@command("memory unpin", "chair", "unpin an item", arg("item_id"))
def cmd_memory_unpin(args, k):
    it = k.memory.set_pinned(args.item_id, False)
    _out(args, it, f"{it['id']} unpinned")

@command("memory retire", "chair", "retire an item", arg("item_id"))
def cmd_memory_retire(args, k):
    it = k.memory.retire(args.item_id)
    _out(args, it, f"{it['id']} retired")

@command("memory restore", "chair", "lift an EXPIRY quarantine: the undo for the heartbeat sweep",
         arg("item_id"))
def cmd_memory_restore(args, k):
    # Audit finding 4. `_memory_expiry` quarantines aged items unattended, and the design calls the
    # sweep "reversible by construction" because `Memory.restore` clears the marker. But nothing in
    # `holon memory` could call it, so the undo existed only for whoever can open a Python shell --
    # which is not who gets paged. Chair-actor, like `retire`: the loop acts unattended, the undo is
    # a deliberate act, and only an expiry is lifted (a retired or superseded item was decided).
    it = k.memory.restore(args.item_id)
    _out(args, it, f"{it['id']} restored" if it else "nothing to restore")

@command("memory promote", "chair", "promote an item to a wider scope", arg("item_id"),
         arg("--to", required=True, help="dept:<slug> or org"))
def cmd_memory_promote(args, k):
    it = k.memory.get_item(args.item_id)
    up = k.memory.add_item(args.to, it["kind"], it["content"], f"promoted:{it['id']}", confidence="high")
    if up["action"] == "created":
        # a promoted item carries its provenance edge on every path, not only consolidation (KB-6)
        k.memory.link(f"mem:{up['id']}", f"mem:{it['id']}", "derived_from")
    _out(args, up, f"{up['id']} {up['action']} in {args.to}")

@command("memory state", "chair", "read or set a project's checkpoint", arg("scope"), arg("--summary"),
         arg("--focus"), arg("--next"))
def cmd_memory_state(args, k):
    if any(v is not None for v in (args.summary, args.focus, args.next)):
        st = k.memory.update_state(args.scope, summary=args.summary, current_focus=args.focus, next_steps=args.next)
    else:
        st = k.memory.get_state(args.scope)
    _out(args, st)

@command("dream run", "chair", "an offline hindsight pass over runs nobody re-read",
         arg("--auto-commit", action="store_true",
             help="commit the proposals without review (the default only proposes)"),
         arg("--limit", type=int, default=200))
def cmd_dream_run(args, k):
    out = k.dream.run(auto_commit=args.auto_commit, limit=args.limit)
    if args.json:
        _out(args, out, "")
        return
    _out(args, out, "\n".join(
        [f"dream {out['run_id']}: {out['status']}",
         f"  read {out['records']} run(s), {out['clusters']} cluster(s), "
         f"{out['mutations']} proposal(s), {out['committed']} committed",
         f"  watermark {out['watermark_from'] or '-'} -> {out['watermark_to'] or '-'}"]
        + [f"  [{m['state']}] {m['content']}" for m in out["proposals"]]) or "nothing to review")

@command("dream report", "any", "one dream pass: what it read and what it proposed",
         arg("run_id"))
def cmd_dream_report(args, k):
    out = k.dream.report(args.run_id)
    _out(args, out, "\n".join(
        [f"dream {out['run_id']}: {out['status']} ({out['proposed']} awaiting review)"]
        + [f"  [{m['state']}] {m['operation']}: {m['content']}" for m in out["proposals"]])
        or "no proposals")

@command("dream approve", "chair", "commit one proposal, or every proposal in a pass",
         arg("run_id"), arg("--mutation"))
def cmd_dream_approve(args, k):
    n = k.dream.approve(args.run_id, args.mutation)
    _out(args, {"committed": n}, f"{n} proposal(s) committed")

@command("dream reject", "chair", "refuse one proposal, or every proposal in a pass",
         arg("run_id"), arg("--mutation"))
def cmd_dream_reject(args, k):
    n = k.dream.reject(args.run_id, args.mutation)
    _out(args, {"rejected": n}, f"{n} proposal(s) rejected")

@command("dream revert", "chair", "undo a committed pass: retire the items it created",
         arg("run_id"))
def cmd_dream_revert(args, k):
    n = k.dream.revert(args.run_id)
    _out(args, {"reverted": n}, f"{n} item(s) reverted")

@command("memory rules", "any", "scoped rules: which briefs each one reaches", mutates=False)
def cmd_memory_rules(args, k):
    rows = k.memory.scoped_rules()
    _out(args, rows, "\n".join(
        f"{r['node_id']}  p{r['priority']}  stages={r['stage_globs'] or 'any'}"
        f"  paths={r['path_globs'] or 'any'}  playbooks={r['playbook_globs'] or 'any'}"
        f"\n    {r['content']}" for r in rows) or "no scoped rules")

@command("memory rule", "chair", "scope an item to some briefs: --stage/--path/--playbook, repeatable",
         arg("item_id"), arg("--stage", action="append", default=[]),
         arg("--path", action="append", default=[]), arg("--playbook", action="append", default=[]),
         arg("--priority", type=int, default=0))
def cmd_memory_rule(args, k):
    it = k.memory.add_scoped_rule(args.item_id, stage_globs=args.stage, path_globs=args.path,
                                  playbook_globs=args.playbook, priority=args.priority)
    _out(args, it, f"{it['id']} is now scoped (stages={args.stage or 'any'}, "
                    f"paths={args.path or 'any'}, playbooks={args.playbook or 'any'})")

@command("memory history", "any", "every version of an item, oldest first: who changed it and why",
         arg("item_id"), mutates=False)
def cmd_memory_history(args, k):
    # Fenced like `show`: a version's snapshot holds what the item SAID, and a prior wording can be
    # steering the caller may not read now.
    item = k.memory.get_item(args.item_id)
    scopes = _read_scopes(k, args)
    if scopes is not None and item["scope"] not in scopes:
        from holon.capabilities.context import TRANSFERABLE_KINDS

        if item["kind"] not in TRANSFERABLE_KINDS:
            raise PermissionError(
                f"item {item['id']} is {item['scope']}/{item['kind']}: its history is another "
                f"department's steering")
    vs = k.memory.history(args.item_id)
    _out(args, vs, "\n".join(
        f"{v['created_at'][:16]}  {v['operation']:<9s} {v['version_id']}"
        + (f"  by {v['actor']}" if v.get("actor") else "")
        + (f"  -- {v['rationale']}" if v.get("rationale") else "") for v in vs)
        or "no versions recorded")

@command("memory revert", "chair", "undo one recorded change: restores the content that version replaced",
         arg("version_id"), arg("--reason"))
def cmd_memory_revert(args, k):
    # Chair-actor: a revert rewrites what the organization believes. `record_version` inside revert
    # means the undo is itself recorded, so the trail has no gaps in either direction.
    it = k.memory.revert(args.version_id)
    _out(args, it, f"{it['id']} reverted to its pre-{args.version_id} content")

@command("memory reword", "chair", "rewrite an item's content: the clean path for a false-positive "
         "or stale wording; goes through the same secret door as a write",
         arg("item_id"), arg("--content", required=True), arg("--reason"))
def cmd_memory_reword(args, k):
    # Chair-actor like `retire`/`revert`: rewriting what the organization believes is a
    # deliberate act. The version trail records the prior text, so the reword is itself
    # undoable -- and it is the only verb that reaches the CONTENT of a live row.
    it = k.memory.reword(args.item_id, args.content, actor=k.actor, rationale=args.reason)
    _out(args, it, f"{it['id']} reworded"
         + (f" ({args.reason})" if args.reason else ""))

@command("memory show", "any", "an item: its content, weight, and its provenance graph", arg("item_id"),
         mutates=False)
def cmd_memory_show(args, k):
    it = k.memory.get_item(args.item_id)
    # A REFUSAL, not a silent empty: `show` is how a person checks whether a row exists, and an
    # employee asking for another department's constraint must be told the fence is why.
    scopes = _read_scopes(k, args)
    if scopes is not None and it["scope"] not in scopes:
        from holon.capabilities.context import TRANSFERABLE_KINDS

        if it["kind"] not in TRANSFERABLE_KINDS:
            raise PermissionError(
                f"item {it['id']} is {it['scope']}/{it['kind']}: another department's steering is "
                f"not yours to read (yours: {', '.join(scopes)})")
    links = {r["rel"]: [] for r in k.mconn.execute(
        "SELECT rel FROM links WHERE from_ref=? OR to_ref=?", (f"mem:{it['id']}",) * 2)}
    for r in k.mconn.execute(
            "SELECT from_ref, to_ref, rel FROM links WHERE from_ref=? OR to_ref=?",
            (f"mem:{it['id']}",) * 2):
        end = r["to_ref"] if r["from_ref"] == f"mem:{it['id']}" else r["from_ref"]
        links.setdefault(r["rel"], []).append(end)
    lineage = [(r[0], r[1], r[2]) for r in k.mconn.execute(
        "WITH RECURSIVE back(id, content, rel) AS ("
        " SELECT superseded_by, content, 'supersedes' FROM items WHERE id=?"
        " UNION ALL SELECT i.superseded_by, i.content, 'supersedes' FROM items i JOIN back b ON i.id=b.id"
        " WHERE i.superseded_by IS NOT NULL) SELECT id, substr(content,1,120), rel FROM back",
        (it["id"],))]
    _out(args, {**it, "links": links, "superseded_chain": lineage},
         f"{it['id']} [{it['scope']}/{it['kind']}] (confidence: {it['confidence']}; uses: {it['uses']}"
         + ("; pinned" if it["pinned"] else "") + ")\n"
         + (it["content"] or "")
         + "\n" + "\n".join(f"{rel}: {', '.join(refs)}" for rel, refs in links.items()))

@command("recall", "any", "one joined answer from the organization's knowledge: memory, episodes, skills, "
         "playbooks. Answers a markdown STRING -- a `markdown` key holding the whole answer as prose, "
         "not rows -- the one command whose payload is prose, because the answer is prose; every "
         "other --json command returns an object or an array of rows",
         arg("question"), arg("--limit", type=int, default=6), arg("--dept"), mutates=False)
def cmd_recall(args, k):
    """R-1, the join surface: the pull-mode counterpart of the context bundle. Deterministic and
    budgeted; every source is a read the kernel already owns. `--dept` (defaulted to an employee
    principal's own department) adds the department skill layer to the scan — where a pool's
    playbooks live — so a rubric line is findable without knowing the playbook's name."""
    q, out = args.question, []
    dept = args.dept
    if dept is None and args.principal.kind == "employee":
        dept = k.org.employee(args.principal.employee_id)["dept"]
    items = _fenced(k.memory.search(q, limit=args.limit), _read_scopes(k, args))
    if items:
        out.append("## Memory\n\n" + "\n".join(
            f"- [{i['scope']}/{i['kind']}] {i['content']} (mem:{i['id']}; confidence: {i['confidence']}"
            + (f"; provenance: {i['provenance']}" if i.get("provenance") else "") + ")" for i in items))
    eps = k.memory.search_episodes(q, limit=max(3, args.limit // 2))
    _scopes = _read_scopes(k, args)
    if _scopes is not None:
        eps = [e for e in eps if e["scope"] in _scopes]
    if eps:
        out.append("## Past work\n\n" + "\n".join(
            f"- {e['ts'][:10]} [{e['scope']}] {e['digest']}" + (f" (task:{e['task_id']})" if e.get("task_id") else "")
            for e in eps))
    hits = k.skills.search(q, limit=args.limit, dept=dept)
    if hits:
        out.append("## Skills and playbooks (protocol + rubric)\n\n" + "\n".join(f"- {h}" for h in hits))
    # F3: the law lived in the other store and no query joined them. `recall` already joins memory,
    # episodes, skills, playbooks and gold standards; the knowledge bases — the distribution's own
    # INTENT, BYLAWS, CONTRACT and AGENTS — join it too, as their `ask` hits with path:lines, so one
    # call answers both "what did we learn" and "what is the rule" (2026-10-21 reachability audit).
    law = k.kb_search(q, limit=max(2, args.limit // 2))
    if law:
        out.append("## Knowledge bases (the distribution's own law, by path:lines)\n\n" + "\n".join(f"- {h}" for h in law))
    gold = []
    try:
        from holon.capabilities.memory import fts_query
        terms = [w.strip('"') for w in fts_query(q).split(" OR ")]
        for r in k.wconn.execute(
                "SELECT w.id AS work_id, o.summary FROM outputs o JOIN tasks w ON w.id=o.task_id"
                " WHERE o.stage='execute' AND o.outcome='pass' AND o.summary IS NOT NULL"
                " ORDER BY o.created_at DESC LIMIT 200"):
            if any(t in (r["summary"] or "").lower() for t in terms):
                gold.append(dict(r))
            if len(gold) >= 3:
                break
    except sqlite3.Error:
        gold = []
    if gold:
        out.append("## Verified results (gold standards)\n\n" + "\n".join(
            f"- {g['work_id']}: {(g['summary'] or '')[:200]}" for g in gold))
    # R-2's sensor: the recall records what it found, and surfaced items gain their use
    # The read-only door is a promise about the session, not only about the stores: a recall that
    # writes its sensor row is a write, so under `--mode ro` the sensor is skipped rather than the
    # read failing (measured 2026-11-04: the native tool's recall returned "attempt to write a
    # readonly database" and the answer was lost after it had already been computed).
    if not k.readonly:
        k.memory.log_recall(q, items=len(items), episodes=len(eps), skills=len(hits), gold=len(gold))
        k.memory.mark_used([i["id"] for i in items], run_id=None)
    if not out:
        _out(args, [], "no matches in memory, episodes, skills, playbooks or gold standards")
        return
    text = f"# Recall: {q}\n\n" + "\n\n".join(out)
    _out(args, {"markdown": text}, text)

@command("law show", "any", "the distribution's law docs (read-only): intent, bylaws, contract", arg("doc", choices=("intent", "bylaws", "contract")),
         mutates=False)
def cmd_law_show(args, k):
    """R-5: agents stop depending on possibly-stale distilled copies for constitutional questions;
    the served file is the distribution's own doc, so no second copy exists to drift."""
    path = {"intent": "docs/INTENT.md", "bylaws": "docs/BYLAWS.md", "contract": "docs/CONTRACT.md"}[args.doc]
    # W1-3 MOVED THIS FILE OFF `parents[1]`. As `cli.py` the module sat one level under the
    # distribution, so `parents[1]` of `__file__` was the repo root; inside the `holon/cli/`
    # package it is `holon/`, and `docs/` is not in there. The kernel's own reader answers the
    # same question for every consumer (`core.paths.distribution_root`), so this uses it rather
    # than re-deriving a depth that changes whenever the file moves again.
    from holon.cli._core import _distribution_root
    p = _distribution_root() / path
    if not p.exists():
        # `NotFound`, for the reason spelled out at `playbook show`: one class for one event.
        from holon.execution.work import NotFound
        raise NotFound(f"the distribution ships no {path}")
    _out(args, {"path": path, "markdown": p.read_text()}, p.read_text())

@command("memory context", "any", "preview the context bundle a stage would receive", AS, arg("task_id"),
         arg("--budget", type=int), mutates=False)
def cmd_memory_context(args, k):
    from holon.capabilities.context import compile_context
    emp = k.org.employee(args.as_) if args.as_ else None
    md, meta = compile_context(k.home, k.work, k.memory, args.task_id,
                               budget=args.budget or int(k.config["context"]["budget_chars"]),
                               recall_floor=int(k.config["context"]["recall_floor_chars"]),
                               employee=emp,
                               predecessors=k.org.predecessors(emp["id"]) if emp else None)
    _out(args, {"markdown": md, **meta}, md)


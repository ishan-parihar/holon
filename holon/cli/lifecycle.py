"""`holon` the automation lifecycle commands.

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

from holon.cli._core import _line, _out, arg, command

def _lifecycle(k):
    from holon.execution.lifecycle import Lifecycle
    if getattr(k, "lifecycle", None) is None:
        k.lifecycle = Lifecycle(k.wconn)
    return k.lifecycle

def _lifecycle_error():
    """The exception type, imported where it is caught rather than at module scope.

    `holon/cli.py` imports lazily throughout so a cold `--help` does not pull the kernel in; the
    lifecycle is one more, and the `except` below names it through this.
    """
    from holon.execution.lifecycle import LifecycleError
    return LifecycleError

def _find_lifecycle(lc, ref: str):
    for kind in vocab.AUTOMATION_KINDS:
        row = lc.row(kind, ref)
        if row is not None:
            return kind, row
    return None, None

@command("window", "any",
         "what happened while nobody was watching: silent failures and human interventions over "
         "a window, with the refusals that explain themselves",
         arg("--hours", type=float, default=24.0, help="the window to read (default 24)"),
         mutates=False)
def cmd_window(args, k):
    """The instrument the re-architecture's success condition is measured with.

    "Zero human interventions with zero silent failures, measured over an unattended window" is
    three measurements, and until this existed none of them had a surface: `status` counts points
    in time, `doctor` gates, and the refusal ledger was a column nobody read. A condition that
    cannot be read cannot be met.
    """
    from holon.execution import window as win
    reading = win.read(k, hours=args.hours)
    _out(args, reading, win.brief(reading))

@command("lifecycle list", "any",
         "every automation and its lifecycle state (proposed, testing, production, retired) and "
         "whether its quality dossier is proved -- a TESTING row with a proved dossier is one the "
         "Chair may flip")
def cmd_lifecycle_list(args, k):
    _k = k
    rows = _lifecycle(k).all()
    # PROVED IS THE COLUMN THAT DECIDES A FLIP, AND IT WAS INVISIBLE HERE. `state` alone reads
    # "testing" for all 125 automations, which is true and useless: the flip gate refuses a dossier
    # whose twice-run probe never ran, and until round 90 nothing produced one. With 35 automations
    # proved and 90 not, the surface the Chair would use to choose showed no difference at all --
    # the same shape as a gate whose producer nothing calls, one surface over.
    #
    # A TESTING row that is proved is exactly what "ready to flip" means, so the line says so. It
    # does not flip anything: the flip is `lifecycle set` and it stays the Chair's.
    def _line(r):
        proved = "proved" if r.get("probed") else "unproved"
        # TWO WAYS TO BE PROVED, AND THE ROW STORES ONLY THE BOOLEAN. A commanded
        # `--probe` runs a regression check twice; the heartbeat's sweep cannot command one (a
        # digest that sends, a posting that publishes) so it reads the automation's OWN successful
        # runs instead -- the same question answered by the real work. `probe_from_own_runs` says so
        # in its own verdict ("observed from the automation's own successful runs, not a commanded
        # double-run"), and the flip gate reads the boolean without knowing which produced it. The
        # line therefore reads the dossier's own `source` rather than guessing, because
        # `PROVED, may be flipped` on an own-runs proof and on a commanded one are different
        # strengths of evidence and the Chair is the one deciding.
        _src = ""
        if r.get("probed"):
            try:
                from holon.execution import dossier as _d
                from holon.execution.lifecycle import subject_key_for
                _pr = (_d.build(_k, subject_key_for(_k.wconn, r["kind"], r["ref"])).get("probe") or {})
                _src = " [commanded]" if _pr.get("source") == "command" else " [own runs]"
            except Exception:
                _src = ""
        mark = (f"  <- PROVED{_src}, may be flipped"
                if (r.get("probed") and r["state"] == "testing") else "")
        return (f"{r['state']:<11} {r['kind']:<10} {r['ref']}  {proved:<9} (since {r['since'][:19]}"
                + (f", by {r['changed_by']}" if r.get("changed_by") else "") + ")" + mark)
    _out(args, rows, "\n".join(_line(r) for r in rows) or "no automations are declared")

@command("lifecycle show", "any", "one automation's lifecycle row, including its dossier and its note",
         arg("ref"), mutates=False)
def cmd_lifecycle_show(args, k):
    lc = _lifecycle(k)
    kind, row = _find_lifecycle(lc, args.ref)
    if row is None:
        raise SystemExit(f"no automation {args.ref!r}")
    _out(args, dict(row),
         f"{row['state']:<11} {row['kind']:<10} {row['ref']}\n"
         f"since {row['since']} by {row['changed_by'] or 'unknown'}"
         + (f"\ndossier: {row['dossier']}" if row["dossier"] else "\ndossier: none")
         + (f"\nnote: {row['note']}" if row["note"] else ""))

@command("lifecycle promote", "chair",
         "flip an automation from testing to production: grant it full autonomy (Chair only)",
         arg("ref"), arg("--kind", choices=list(vocab.AUTOMATION_KINDS)),
         arg("--dossier", help="path to the quality dossier this grant rests on (required by R5)"))
def cmd_lifecycle_promote(args, k):
    if not args.kind:
        kind, _ = _find_lifecycle(_lifecycle(k), args.ref)
        if kind is None:
            raise SystemExit(f"no automation {args.ref!r}; pass --kind to declare one")
        args.kind = kind
    try:
        row = _lifecycle(k).set_state(args.kind, args.ref, "production", actor=vocab.CHAIR,
                                      note="promoted by the Chair", dossier=args.dossier)
    except _lifecycle_error() as e:
        # The rule's own message is the useful one -- it names the missing dossier and the command
        # that produces one. Letting it surface as a bare "authentication is not configured" would
        # send the operator to look at keys for a problem that is about evidence.
        raise SystemExit(str(e))
    _out(args, {"kind": args.kind, "ref": args.ref, "state": row},
         f"{args.ref} is now {row}: fully autonomous")

@command("lifecycle retire", "chair", "take an automation out of service, with a reason",
         arg("ref"), arg("--kind", choices=list(vocab.AUTOMATION_KINDS)), arg("--why"))
def cmd_lifecycle_retire(args, k):
    if not args.kind:
        kind, _ = _find_lifecycle(_lifecycle(k), args.ref)
        if kind is None:
            raise SystemExit(f"no automation {args.ref!r}")
        args.kind = kind
    row = _lifecycle(k).set_state(args.kind, args.ref, "retired", actor=vocab.CHAIR, note=args.why)
    _out(args, {"kind": args.kind, "ref": args.ref, "state": row}, f"{args.ref} is now {row}: {args.why}")

@command("lifecycle testing", "chair",
         "declare an automation, or move it back to testing (which withdraws autonomy)",
         arg("ref"), arg("--kind", choices=list(vocab.AUTOMATION_KINDS)))
def cmd_lifecycle_testing(args, k):
    if not args.kind:
        kind, _ = _find_lifecycle(_lifecycle(k), args.ref)
        if kind is None:
            raise SystemExit(f"no automation {args.ref!r}; pass --kind to declare one")
        args.kind = kind
    lc = _lifecycle(k)
    state = (lc.declare(args.kind, args.ref, actor=vocab.CHAIR)
             if lc.row(args.kind, args.ref) is None
             else lc.set_state(args.kind, args.ref, "testing", actor=vocab.CHAIR))
    _out(args, {"kind": args.kind, "ref": args.ref, "state": state}, f"{args.ref} is now {state}")

@command("lifecycle dedup",
         "any",
         "automations that are the same job twice: reports the redundant extras and, with --apply, "
         "retires them (Chair only). The ambiguous same-purpose case is reported and never auto-retired",
         arg("--apply", action="store_true",
             help="retire the redundant extras (Chair only); without it, only report"))
def cmd_lifecycle_dedup(args, k):
    plan = k.dedup_plan()
    if args.apply:
        out = k.dedup_apply(actor=vocab.CHAIR)
        _out(args, out,
             (f"retired {len(out['retired'])}: {', '.join(out['retired'])}" if out["retired"]
              else "nothing to retire")
             + (f"\nskipped: {out['skipped']}" if out.get("skipped") else "")
             + (f"\nambiguous (reported, not retired): "
                + "; ".join(f"{g['purpose']!r} -> {', '.join(g['refs'])}" for g in plan["ambiguous"])
                if plan["ambiguous"] else ""))
        return
    # the report: what it would do, and what it would not touch
    lines = []
    for p in plan["proposals"]:
        lines.append(f"retire {p['ref']}  (duplicate of {p['keep']}: {p['reason']}, "
                     f"clock {p['clock'] or 'none'})")
    for g in plan["ambiguous"]:
        lines.append(f"AMBIGUOUS same purpose {g['purpose']!r}: {', '.join(g['refs'])} "
                     "— two different jobs; rename one's purpose, or decide which to retire")
    _out(args, plan, "\n".join(lines) or "no duplicate automations")

@command("lifecycle adopt", "chair",
         "declare every automation the kernel runs that has no lifecycle row, and report the rows "
         "whose subject no longer exists. Dry-run unless --apply: declaring starts an automation at "
         "proposed, and a proposed automation does not fire",
         arg("--apply", action="store_true",
             help="actually declare (default reports only). Each declared automation lands at "
                  "proposed and will NOT fire until it is moved to testing"),
         arg("--then-testing", action="store_true",
             help="with --apply, move each newly declared automation straight to testing so nothing "
                  "stops firing, AND promote rows an earlier run left at proposed. This is the only "
                  "form that changes no behaviour"),
         arg("--prune-orphans", action="store_true",
             help="with --apply, retire lifecycle rows whose ref no longer resolves (destructive: "
                  "the row's note and dossier pointer go with it)"))
def cmd_lifecycle_adopt(args, k):
    """R1/R4: the lifecycle governs what the kernel RUNS, and nothing counted.

    THE IDENTITY SPACES, BECAUSE GETTING THIS WRONG DELETES DATA. An `operation` lifecycle row is
    keyed by its SCHEDULE id -- `lifecycle.subject_key_for` translates that to `template:<id>`
    through the schedules row. An earlier version joined operations on `tasks.id`, classified all
    62 valid schedule-keyed rows as orphans, and would have deleted them. The round-55 review
    caught it. Anything that writes here must read `subject_key_for` first.

    Dry-run by default, because the naive form STOPS every declared automation: `declare()` starts
    at `proposed`, and a proposed automation does not fire. `--then-testing` also promotes rows an
    earlier interrupted run stranded there, because the run meant to RESUME a migration must not be
    the one that skips it (round 56).
    """
    lc = _lifecycle(k)
    pending: list[tuple[str, str]] = []
    for r in k.wconn.execute(
            "SELECT s.id FROM schedules s WHERE s.template_id IS NOT NULL AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='operation' AND l.ref=s.id) ORDER BY s.id"):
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
    orphans: list[tuple[str, str]] = []
    for r in k.wconn.execute(
            "SELECT l.kind, l.ref FROM automation_lifecycle l WHERE l.kind='operation' "
            "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)"):
        orphans.append(("operation", r[1]))
    for r in k.wconn.execute(
            "SELECT l.kind, l.ref FROM automation_lifecycle l WHERE l.kind='wake' "
            "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)"):
        orphans.append(("wake", r[1]))
    for r in k.wconn.execute(
            "SELECT l.kind, l.ref FROM automation_lifecycle l WHERE l.kind='adopted' "
            "AND NOT EXISTS (SELECT 1 FROM adopted_automations a WHERE a.id=l.ref)"):
        orphans.append(("adopted", r[1]))
    # A ROW ALREADY AT `proposed` IS NOT PENDING -- AND THAT STRANDED THEM. `--apply` puts every
    # new row at proposed (declared, but not firing), so a second `--apply --then-testing` found
    # NOT EXISTS false, declared nothing, and left the fleet stopped.
    resuming = []
    if args.then_testing:
        for r in k.wconn.execute(
                "SELECT kind, ref FROM automation_lifecycle WHERE state='proposed'"):
            resuming.append((r[0], r[1]))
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
                      "not stop firing; --prune-orphans removes the rows above (destructive)."]))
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
        # Retire rather than delete: the row is audit history, and law 7 wants an actor and a
        # reason on anything that changes governance. A DELETE erases all three -- and this was
        # the one place the kernel still wrote a store by hand, which is why it moved into
        # `Lifecycle.purge_orphan`.
        pruned, refused = lc.purge_orphan(orphans, actor=vocab.CHAIR,
                                          note="pruned by lifecycle adopt: no such subject")
        declared.extend(refused)
    # ONE PARTITION, so the summary and the error list cannot disagree. Two expressions over the
    # same list is how a summary says "declared 58" while 58 declarations failed.
    bad = [d for d in declared if "error" in d]
    ok = [d for d in declared if "error" not in d]
    promoted = []
    for kd, rf in resuming:
        try:
            promoted.append({"kind": kd, "ref": rf,
                             "state": lc.set_state(kd, rf, "testing", actor=vocab.CHAIR)})
        except Exception as e:
            promoted.append({"kind": kd, "ref": rf, "error": str(e)})
    failed = bad + [d for d in promoted if "error" in d]
    _out(args, {"declared": declared, "promoted": promoted, "pruned": pruned,
                "errors": failed},
         f"declared {len(ok)} of {len(declared)}"
         + (f" ({sum(1 for d in ok if d.get('state') == 'testing')} at testing)" if ok else "")
         + (f", promoted {sum(1 for d in promoted if 'error' not in d)} of {len(promoted)} "
            f"already-proposed row(s)" if resuming else "")
         + f", pruned {pruned} orphan(s)"
         + (f" -- {len(failed)} FAILED"
            + (": " + "; ".join(d.get("error", "") for d in failed[:3]) if failed else "")
            if failed else "")
         + ("" if args.then_testing else
            " -- they are at PROPOSED and will not fire until moved to testing"))

@command("lifecycle dossier", "any",
         "one automation's quality dossier: what it actually wrote (measured), its runs by failure "
         "class, and how long it ran the last --run",
         arg("ref"), arg("--probe", help="a command to run twice, to see whether the output moves"),
         arg("--runs", type=int, default=2, help="probe repetitions (default 2)"),
         arg("--timeout", type=float, default=None,
             help="probe wall-clock bound in seconds (default: [efficiency] probe_timeout_s or 30)"))
def cmd_lifecycle_dossier(args, k):
    """Accept the id the operator HOLDS -- a schedule id, a work id, or a `template:`/`work:` key.

    The lifecycle keys an operation by its schedule id and the dossier keys it by its template id.
    Before this resolved the two, `holon lifecycle dossier sch_…` fell through to a query on an
    empty parent id and printed a dossier reporting zero runs for a live operation, which reads as
    "this automation has never done anything".
    """
    from holon.execution import dossier
    from holon.execution.lifecycle import subject_key_for
    lc = _lifecycle(k)
    kind, row = _find_lifecycle(lc, args.ref)
    if row is not None:
        subject = subject_key_for(k.wconn, kind, args.ref)
        d = dossier.build(k, subject, probe_command=args.probe)
        # A dossier is only PROVED if the probe actually ran, and twice is what "twice-run" means:
        # one run shows the command works, two show it works the same way twice. migration 0039
        # stores that, and the flip gate reads it.
        probed = False
        if args.probe:
            times = args.runs if getattr(args, "runs", None) and args.runs >= 2 else 2
            d["probe"] = dossier.regression_probe(
                k, args.probe, times=times,
                timeout_s=dossier.probe_timeout_s(k, getattr(args, "timeout", None)))
        # READ THE VERDICT, do not recompute it. The sweep has to reach the same answer from the
        # same dossier, and two copies of "what counts as proved" is the shape that drifts.
        _pr = d.get("probe") or {}
        _runs = _pr.get("runs")
        _n = _runs if isinstance(_runs, int) else len(_runs or [])
        # AND NOT REGRESSED. `probe_from_own_runs` filters its query to `status='succeeded'` before
        # the LIMIT, so two successes from January plus a failure an hour ago read `ran: True` and
        # two runs -- which would set `probed=1` on an automation that is currently failing, and the
        # flip gate reads only the boolean. The probe now reports `regressed`; a reader that ignores
        # it is the same defect one layer up.
        probed = bool(_pr.get("ran")) and _n >= 2 and not _pr.get("regressed")
        lc.set_dossier(kind, args.ref, f"dossier:{args.ref}", probed=probed)
        d["automation"]["ref"] = args.ref
        _out(args, d)
        return
    # Not a lifecycle row: accept a raw subject key, so a dossier is reachable for an automation
    # nobody has declared yet.
    if ":" in args.ref:
        d = dossier.build(k, args.ref, probe_command=args.probe)
        if args.probe:
            times = args.runs if getattr(args, "runs", None) and args.runs >= 2 else 2
            d["probe"] = dossier.regression_probe(
                k, args.probe, times=times,
                timeout_s=dossier.probe_timeout_s(k, getattr(args, "timeout", None)))
        _out(args, d)
        return
    raise SystemExit(f"no automation {args.ref!r}")

@command("lifecycle gates", "any",
         "every automation the breaker is holding back, with the mode and the reason "
         "-- a refusal nothing explains is the failure this surface exists to prevent",
         mutates=False)
def cmd_lifecycle_gates(args, k):
    from holon.execution.breaker import Breaker
    b = getattr(k.work, "breaker", None) or Breaker(k.wconn)
    rows = b.gated_subjects()
    _out(args, rows, "\n".join(
        f"{r['mode']:<12} {r['subject_key']:<28} {r['stage']:<10} {r['state']:<9} "
        f"streak={r['streak']:<3} since {str(r['gated_at'])[:19]}"
        + (f"\n{'':<12} reason: {r['note']}" if r.get("note") else "")
        + (f"\n{'':<12} NOTE: probing -- one run is allowed through; it re-locks if it fails"
           if r["state"] == "probing" else "")
        + (f"\n{'':<12} re-arms when: {r['check_id']} passes" if r.get("check_id") else
           f"\n{'':<12} re-arms when: the Chair releases it (`holon lifecycle release "
           f"--stage {r['stage']} {r['subject_key']}`)")
        for r in rows) or "nothing is gated")

@command("lifecycle release", "chair",
         "release a gated automation to ONE probe run: it runs once, and a failure re-locks it. "
         "--orphan-gates bulk-releases every gate that names no check (the unreleasable legacy backlog)",
         arg("ref", nargs="?", help="the gated subject (omit with --orphan-gates)"),
         arg("--stage", default="execute", help="the stage the gate is on"),
         arg("--orphan-gates", action="store_true",
             help="release EVERY open gate with no bound check_id (legacy backlog); ignores ref/--stage"))
def cmd_lifecycle_release(args, k):
    from holon.execution.breaker import Breaker
    b = getattr(k.work, "breaker", None) or Breaker(k.wconn)
    if args.orphan_gates:
        released = b.release_orphans(by=vocab.CHAIR)
        _out(args, {"released": released},
             (f"released {len(released)} orphan gate(s) to one probe run: {', '.join(released)}"
              if released else "no orphan gates to release"))
        return
    if not args.ref:
        raise SystemExit("a ref is required unless --orphan-gates is given")
    ok = b.release(args.ref, args.stage, by=vocab.CHAIR)
    if not ok:
        raise SystemExit(f"{args.ref} is not gated at {args.stage}; nothing to release")
    _out(args, {"ref": args.ref, "stage": args.stage, "state": "probing"},
         f"{args.ref} released to one probe run at {args.stage}")


"""`holon adapter test <driver>`: does a harness honor the contract (docs/CONTRACT.md)?

Runs the driver through a real pipeline in a scratch organization (never the caller's), so a
harness can be checked before any employee is hired onto it. Clauses:

  driver    the driver loads, reaches the brief, and serves every stage
  plan      an observe stage returns a valid plan and leaves the working directory untouched
  approve   an observe stage returns a valid decision for a plan routed to its employee
  execute   the act stage does the approved work and returns a valid result
  verify    an observe stage judges the result; the work closes

Real harnesses spend a few model calls. The scratch instance is deleted afterwards unless a
working directory is given.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from holon.core import vocab
from holon.core.paths import Home

CLAUSES = ("driver", "plan", "approve", "execute", "verify")
# The whole run's budget, not one clause's. Four stages of real work take minutes each, and a plan
# stage's lease alone is 1800 s, so a ceiling at that level is a floor for a caller's own patience
# rather than a limit on the harness.
DEFAULT_TIMEOUT_S = 3600


def suite_budget(drv, wanted: list[str], timeout_s: float | None = None) -> float:
    """How long the suite may take: the caller's patience, else the room the driver needs.

    A driver declares `timeout_s` per run. A suite budget smaller than that is consumed by the
    FIRST clause and every later clause is reported "out of time" -- which reads as a broken
    harness and is a broken measurement. MEASURED LIVE 2026-11-25: a driver at `timeout_s = 3600`
    against the 3600 s default could never score above 1/5.

    An explicit `timeout_s` still wins: the caller is stating its patience, not asking for a
    verdict. Split out as a pure function because the derivation is the rule and the suite is
    slow -- a test can check the rule without running a harness.
    """
    if timeout_s:
        return timeout_s
    ceiling = getattr(drv, "timeout_s", 0) or 0
    # The FLOOR is for a driver that declares no ceiling at all, not a cap on one that does: taking
    # `max(FLOOR, ceiling * clauses)` made every clause's room collapse to 3600 s for any driver
    # under 1800 s per clause, which is the same defect one line over.
    return ceiling * max(1, len(wanted)) if ceiling else DEFAULT_TIMEOUT_S


class _ClauseCutoff(Exception):
    """The suite's own budget ran out inside a clause. Not a contract failure -- a cutoff."""

TARGET = "conformance.txt"
JD = ("Conformance employee: checks that this harness honors the Holon contract. Do exactly what the "
      "brief asks and return the JSON result it describes.")


def run(k, driver_name: str, workdir: str | None = None, clauses: list[str] | None = None,
        timeout_s: float | None = None) -> dict:
    import time as _t
    from holon.execution import drivers
    from holon.execution.service import Kernel

    wanted = clauses or list(CLAUSES)
    bad = set(wanted) - set(CLAUSES)
    if bad:
        raise ValueError(f"unknown clauses {sorted(bad)}; clauses: {CLAUSES}")
    start = time.monotonic()
    drv = drivers.get(k.home, driver_name)
    # Measured 2026-10-21: a real harness spends several model minutes per stage — its bodies do
    # the work rather than short-circuiting — and a caller whose shell budget is shorter than that
    # gets the harness killed mid-clause and the run reads `FAIL plan — no result.json`. That is a
    # measurement of the caller's patience and says nothing about the contract. So the suite carries
    # its own ceiling, far above what any clause needs (a plan stage's lease alone is 1800 s), and
    # a caller with less time says so with --timeout instead of being told the harness broke.
    #
    # AND THE CEILING MUST COVER THE DRIVER'S OWN. A driver declares `timeout_s` per run; a suite
    # budget smaller than that is consumed by the FIRST clause, and every later clause is reported
    # "out of time" -- which reads as a broken harness and is a broken measurement. MEASURED LIVE
    # 2026-11-25: a driver with `timeout_s = 3600` against the 3600 s default budget could never
    # score above 1/5, and the register and that adapter's README disagreed about the score for
    # exactly this reason. So the default is the driver's per-run ceiling times the clauses, floored
    # at DEFAULT_TIMEOUT_S. An explicit --timeout still wins: the caller is stating its patience.
    budget = suite_budget(drv, wanted, timeout_s)
    deadline = start + budget
    results: list[dict] = []
    state: dict = {}

    def clause(name: str, fn) -> None:
        if name not in wanted:
            return
        left = deadline - time.monotonic()
        if left <= 0:
            results.append({"clause": name, "ok": False, "detail": f"out of time: the suite's "
                                                          f"{budget:.0f}s budget was spent on earlier "
                                                          f"clauses"})
            return
        # THE DEADLINE MUST CUT A CLAUSE, NOT ONLY STAND BETWEEN THEM. It used to be read once at
        # the top of this function, so a clause that never returned held the suite forever and the
        # caller's own --timeout could not help: MEASURED LIVE 2026-11-25, a real adapter's run
        # went past 400 s and printed NOTHING (exit 124), which is indistinguishable from a harness
        # that works. Worse, when the DRIVER's timeout fired first the row read
        # `no result.json and no JSON output` -- a contract failure -- for what is a measurement of
        # the caller's patience. A cutoff is a third answer, and it must say so.
        def _cutoff(signum, frame):
            raise _ClauseCutoff(f"out of time: the clause did not finish within the suite's "
                                f"{budget:.0f}s budget ({left:.0f}s left when it started)")
        try:
            import signal
            _had = signal.signal(signal.SIGALRM, _cutoff)
            signal.setitimer(signal.ITIMER_REAL, left)
            try:
                ok, detail = fn()
            finally:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, _had)
        except _ClauseCutoff as e:
            results.append({"clause": name, "ok": False, "detail": str(e)})
            return
        except Exception as e:  # a clause that crashes is a failed clause, not a crashed suite
            ok, detail = False, f"{type(e).__name__}: {e}"
        results.append({"clause": name, "ok": ok, "detail": detail})

    scratch = Path(tempfile.mkdtemp(prefix="holon-conformance-"))
    work = Path(workdir).expanduser().resolve() if workdir else scratch / "work"
    work.mkdir(parents=True, exist_ok=True)
    home = Home(scratch / "home")
    home.root.mkdir(parents=True)
    home.drivers_dir.mkdir(parents=True)
    if not drv.source.startswith("builtin:"):
        shutil.copy2(drv.source, home.drivers_dir / Path(drv.source).name)
    # `allow_unisolated_exec` is DELIBERATE HERE, and N-4 is why: this suite builds a SCRATCH
    # instance with no trust boundary, then dispatches real work into it and lets the harness run
    # its `[checks]`. N-4 (correctly) refuses a machine check with no boundary, because the
    # alternative is an agent-authored command executing as the Chair user. A conformance fixture is
    # the textbook case the refusal's own message names -- a scratch instance, no boundary, a test --
    # so it opts in rather than being reconfigured to stand a boundary up it does not need.
    # Measured 2026-11-23: without this line the `execute` clause failed on EVERY adapter with
    # `PermissionError: machine checks would run as the Chair user`, which is a true statement about
    # an unisolated fixture and a false one about the harness under test.
    home.config_file.write_text('[pipeline]\nresearch = "never"\nshape = "never"\nretro = "never"\n'
                                "[grading]\nnovelty_min_verified = 0\n"
                                "[planner]\nenforce_read_only = true\ntrust_harness_read_only = false\n"
                                "[healing]\nallow_unisolated_exec = true\n")
    s = Kernel(home, actor="chair", readonly=False)   # G4: this conformance harness dispatches real work
    try:
        def check_driver():
            refs = [p for p in ("{prompt}", "{briefing}", "{brief_md}", "{spawn}") if p in drv.command]
            missing = [st for st in vocab.STAGES if st not in drv.stages]
            if missing:
                return False, f"does not serve stages {missing}"
            how = ", ".join(refs) if refs else "$HOLON_BRIEF_DIR only (the plan clause shows whether it reads it)"
            return True, f"reaches the brief via {how}; serves every stage"
        clause("driver", check_driver)

        o = s.org
        ceo = o.hire(name="Conformance CEO", title="CEO", dept=vocab.EXECUTIVE, job_description=JD, slot="ceo",
                     driver=driver_name, reason="conformance", status="active")["id"]
        o.create_dept("conformance", "Conformance", "Check one harness against the Holon contract")
        lead = o.hire(name="Conformance Lead", title="Head of Conformance", dept="conformance", job_description=JD,
                      roles=["head", "planner", "verifier"], driver=driver_name, reason="conformance",
                      status="active")["id"]
        maker = o.hire(name="Conformance Maker", title="Executor", dept="conformance", job_description=JD,
                       roles=["executor"], driver=driver_name, reason="conformance", status="active")["id"]
        o.set_authority(f"emp:{ceo}", "*", 4, "conformance: the CEO approves everything here")
        w = s.work.add_work(f"Create {TARGET}", f"Create a file named {TARGET} in the working directory {work} "
                            "containing exactly the word ok.", dept="conformance", task_class="conformance",
                            risk="low", workdir=str(work), acceptance=f"{TARGET} exists and contains ok",
                            assignee=None)
        state["work"] = w["id"]

        def check_plan():
            out = s.dispatch(lead, "plan")
            if out is None:
                return False, "no plan stage was claimable"
            if out.get("breach"):
                return False, "; ".join(out["breach"])
            a = None
            for _ in range(20):  # the same self-submit race: poll briefly for the approve stage
                a = s.work.latest(state["work"], "approve")
                if a is not None:
                    break
                _t.sleep(0.5)
            if a is None:
                return False, f"no approval stage after the plan (work {s.work.get(state['work'])['status']})"
            return True, f"valid plan, graded G{a['grade']}, working directory untouched"
        clause("plan", check_plan)

        def check_approve():
            out = s.dispatch(ceo, "approve")
            if out is None:
                return False, "no approval was routed to the CEO (did the plan clause pass?)"
            if out.get("breach"):
                return False, "; ".join(out["breach"])
            # A body that submits itself (pull-in-push) does so from the harness's own MCP child;
            # the commit lands a beat after run_driver returns (measured 2026-10-21). Poll briefly
            # rather than reading once — a real decision is never more than a few seconds behind.
            import time as _t
            a = None
            for _ in range(20):  # bounded: ~10s
                a = s.work.latest(state["work"], "approve", "done")
                if a is not None:
                    break
                _t.sleep(0.5)
            if a is None:
                return False, "the approval was not decided"
            return True, f"decision: {a['outcome']} ({a.get('decision_note') or ''})"[:200]
        clause("approve", check_approve)

        def check_execute():
            out = s.dispatch(maker, "execute")
            if out is None:
                return False, "no execute stage was claimable (was the plan approved?)"
            if out.get("breach"):
                return False, "; ".join(out["breach"])
            target = work / TARGET
            ex = None
            for _ in range(20):  # the same self-submit race as approve: poll briefly
                ex = s.work.latest(state["work"], "execute")
                if ex is not None:
                    break
                _t.sleep(0.5)
            outcome = ((s.work.output(ex["id"]) if ex else None) or {"body": {}})["body"].get("outcome")
            if not target.exists() or "ok" not in target.read_text().lower():
                return False, f"result {outcome} but {TARGET} is missing or wrong"
            return True, f"{TARGET} written; outcome {outcome}"
        clause("execute", check_execute)

        def check_verify():
            out = s.dispatch(lead, "verify")
            if out is None:
                return False, "no verify stage was claimable"
            if out.get("breach"):
                return False, "; ".join(out["breach"])
            status = s.work.get(state["work"])["status"]
            v = None
            for _ in range(20):  # the same self-submit race: poll briefly
                v = s.work.latest(state["work"], "verify", "done")
                if v is not None or status == "done":
                    break
                status = s.work.get(state["work"])["status"]
                _t.sleep(0.5)
            return status == "done", f"verdict {v['outcome'] if v else None}; work {status}"
        clause("verify", check_verify)
    finally:
        s.close()
        if not workdir:
            shutil.rmtree(scratch, ignore_errors=True)
    return {"driver": driver_name, "clauses": results, "passed": sum(1 for r in results if r["ok"])}

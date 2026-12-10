"""`holon doctor`: checks an instance's live state. lint.py checks artifacts; this checks data.

Each finding is {severity: error | warning, check, message}. Errors mean the organization's
guarantees do not hold right now and need the Chair.
"""

from __future__ import annotations

import json
import subprocess
import re
import os
import shutil
import sqlite3
import stat
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.core.paths import distribution_root as _distribution_root
from holon.core import vocab
from holon.core.db import connect, now
from holon.execution.org import approver_ref
from holon.execution import breaker
from holon.execution import autonomy
from holon.execution.service import operation_commands
import time
from time import monotonic as _monotonic

# the strategy seam's versions this Holon reads (CONTRACT §9a); a store declaring another is
# reported, not guessed at
EXTERNAL_STORE_VERSIONS = ("1",)

# Three tick cadences (2 min each) without a stamp: the heartbeat is dead. One rule, called by both
# the `heartbeat.stale` doctor check AND the out-of-tick `holon watchdog` — so a watchdog can never
# disagree with the doctor about what "stale" means.
HEARTBEAT_STALE_MIN = 6


def _tick_completed_epoch(k) -> float | None:
    """`.clock/tick_state.json`'s `completed_ok_at`, or None when absent/unreadable.

    The truthful half of the heartbeat (observability phase 1): `last_tick` records when a tick
    STARTED looking alive; this records when one last COMPLETED its sweep. A tick that raises
    after stamping `started` leaves this frozen — the half-dead shape the single stamp hid.
    """
    try:
        st = json.loads((k.home.root / ".clock" / "tick_state.json").read_text())
        v = st.get("completed_ok_at")
        return float(v) if v else None
    except (OSError, ValueError, TypeError):
        return None


def heartbeat_age_minutes(k) -> tuple[str, float | None]:
    """The age of the last COMPLETED-OK tick in minutes: 'fresh' | 'stale' | 'absent' | 'unreadable'.

    An ABSENT stamp is NOT a dead clock (a young instance has not ticked yet); an UNREADABLE one is
    the same exposure as a stale one (the heartbeat cannot prove it is alive). Only a stamp that
    exists, reads, and is older than `HEARTBEAT_STALE_MIN` is 'stale'. Returns `(state, age_min)`.

    The stamp is `.clock/tick_state.json:completed_ok_at` when the kernel writes it (every tick
    since observability phase 1), falling back to `.clock/last_tick` for a home whose ticks
    predate it — both mean "a tick finished", never "a tick began".
    """
    completed = _tick_completed_epoch(k)
    if completed is not None:
        at = completed
    else:
        stamp = k.home.root / ".clock" / "last_tick"
        if not stamp.exists():
            return ("absent", None)
        try:
            at = float(stamp.read_text().strip())
        except (ValueError, OSError):
            return ("unreadable", None)
    # A STAMP THAT CANNOT BE A TIME IS NOT A FRESH ONE. Measured live 2026-12-01: `.clock/last_tick`
    # held TWENTY digits -- two epoch seconds concatenated, 35 s apart -- and `int()` read it as an
    # instant ~170 years away. `age` was hugely negative, so this check, `_aos_up` and `holon
    # watchdog` all read "fresh" for as long as the file stayed that way: the one instrument whose
    # job is to notice a dead clock was silently blinded by corruption in its own sensor. A stamp
    # in the future by more than a minute, or before 2020 (the format's own epoch), proves nothing
    # -- which is exactly what `unreadable` means, and what opens the incident.
    now = time.time()
    if at > now + 60 or at < 1_577_836_800:
        return ("unreadable", None)
    age = (now - at) / 60
    return ("stale" if age > HEARTBEAT_STALE_MIN else "fresh", age)


def _isolation(k, add) -> dict:
    """The trust boundary (docs/BYLAWS.md §11), checked from the agent's side: the runner is asked, as the
    agent user, who it is and what it can reach.

    Returns which parts answer, so `aos.up` can ask the whole question without paying for a
    second probe: a check that answers "is the AOS up?" by spawning another agent process would
    double the cost of every doctor run for a fact already measured ten lines earlier."""
    parts = {"runner": False, "broker": False}
    if not k.isolation:
        # Absent, not merely off. Every body this instance dispatches runs as the kernel's own user,
        # so one of them with a shell can read the Chair key and write work.db — the exact failure
        # the boundary exists to prevent, and the one the heartbeat must not sleep through. It is an
        # error, not a warning: the heartbeat turns only errors into incidents
        # (`service.py`: `if f["severity"] == "error"`), and measured 2026-10-23 a live instance
        # carried this as a warning, so the exposure reached nobody. The kernel already rates a
        # promised-but-runnerless boundary an error (`isolation.runner`); an absent one is the
        # same exposure a step wider, and paying sentence for it is a sentence the organization's
        # own databases pay.
        add("error", "isolation.off", "agents run as the kernel's user: one with a shell can read the Chair key and "
            "write work.db (set [isolation] agent_user; `holon isolation plan`)")
        return parts
    # Half-built boundary: the config names the user but the root step never ran. The Chair's
    # live run 2026-10-25 found the sequence's own step 1 missing (`sh: /tmp/holon-isolation.sh: No
    # such file or directory`): every step after it fails on a machine that *looks* configured,
    # because the config row exists and the user does not. The message must name the regeneration
    # command, which is durable by default now: the script lives at
    # $HOLON_HOME/isolation/setup.sh and `holon isolation plan` rewrites it.
    import pwd
    agent = k.isolation["agent_user"]
    try:
        pwd.getpwnam(agent)
    except KeyError:
        script = k.home.root / "isolation" / "setup.sh"
        add("error", "isolation.half", f"[isolation] names agent user {agent!r}, which does not exist: the "
            f"root step never ran. `holon isolation plan` regenerates the script at {script}, "
            f"then run it as root (`sudo sh {script}`)")
        return parts
    from holon.execution import isolation
    try:
        p = isolation.probe(k)
    except (isolation.IsolationError, OSError) as e:
        add("error", "isolation.runner", f"the runner does not answer ({e}): no agent can run")
        return parts
    parts["runner"] = True
    if p["error"] or p["user"] != k.isolation["agent_user"]:
        parts["runner"] = False
        add("error", "isolation.runner", f"the runner runs as {p['user']!r}, not {k.isolation['agent_user']!r}"
            + (f" ({p['error']})" if p["error"] else ""))
    for f in p["readable_secrets"]:
        add("error", "isolation.secrets", f"the agent user can read {f}")
    for f in p["unwritable"]:
        add("error", "isolation.reach", f"the agent user cannot write {f}, which is in its reach "
                                        "(holon isolation apply --force)")
    for f in p["unreadable"]:
        add("error", "isolation.reach", f"the agent user cannot read {f}, which it needs "
                                        "(holon isolation apply --force)")
    # A PARENT WITH NO `x` BLOCKS A CHILD THAT HAS IT. Measured live 2026-11-23:
    # one instance's `scripts/` granted the agent user `---` -- no access at all -- while every
    # sibling tree (`capabilities/`, `skills/`, `departments/`) granted `--x`. The script inside was
    # `-rwxr-xr-x` with an ACL of `u:<agent>:r-x`, READABLE, and still failed, because opening a file
    # needs `x` on EVERY parent.
    #
    # It matters because of what the error SAID: "can't open file ... Permission denied", naming the
    # file. A reader checks the file, finds it readable, and concludes the check is lying -- and the
    # real defect (the directory) is the one thing nobody looks at. This check also masked a second
    # fault: once `x` was granted, the same check reported its true answer, "credential store absent".
    #
    # So the rule is a mismatch, not a mode: for each path in the reach, if the agent has ANY right on
    # the file but no `x` on a parent, the grant is broken in the exact way this error lies about.
    _agent = k.isolation.get("agent_user") if k.isolation else None
    if _agent:
        try:
            for _f in list(p.get("unreadable") or []) + list(p.get("unwritable") or []):
                _fp = Path(_f).expanduser()
                if not _fp.exists():
                    continue
                _own = None
                _blk = None
                for _q in [_fp, *_fp.parents]:
                    try:
                        _ap = subprocess.run(["getfacl", "-p", str(_q)], capture_output=True, text=True)
                        _acl_txt = _ap.stdout or ""
                    except Exception:
                        _acl_txt = ""
                    _ent = [ln.strip() for ln in _acl_txt.splitlines()
                            if ln.startswith(f"user:{_agent}:")]
                    _perm = _ent[0].split(":")[-1] if _ent else ""
                    if _q == _fp and "r" in _perm:
                        _own = _q
                    if "x" not in _perm:
                        _blk = _q
                        break
                if _own and _blk:
                    add("error", "isolation.reach",
                        f"the agent user may read {_own} but cannot TRAVERSE {_blk}, so it cannot "
                        f"reach it: opening a file needs `x` on every parent. The error this produces "
                        f"names the FILE, which is readable -- the cause is the parent. Grant `x` "
                        f"(`holon isolation apply --force`, or setfacl -m u:{_agent}:x {_blk})")
        except Exception as e:                                    # pragma: no cover - defensive
            add("warning", "isolation.reach_check",
                f"a reach path's parents could not be checked: {e}")

    # A SMOKE CHECK THAT NAMES A PATH THE AGENT CANNOT TRAVERSE IS A CHECK THAT FAILS FOREVER, and it
    # fails with a message that names nothing about reach.
    #
    # MEASURED LIVE 2026-11-23: two critical checks blocked their departments (stranding 88 ready
    # stages between them), each with a cause the plan never declared --
    #   career-pipeline  `DESLOP=.../.agents/skills/slopmonster/tools/deslop.py`   "not found"
    #   community-loo    `.../holon/scripts/loo_search_reachable.py`             "Permission denied"
    # Round 102 fixed the second by granting `x` on `holon/scripts`. This round found the FIRST was
    # the same shape one tree over (`.agents` grants `---` while its children grant `r-x`) -- so the
    # fix was an instance and the DEFECT was a rule: nothing in the plan or the doctor ever asked
    # whether a smoke check's command can reach what it names.
    #
    # Measured across every check: **102 paths named by smoke checks sit outside the declared reach**
    # (most benign -- /bin, /dev/null -- but the ones that fail are exactly those the runner cannot
    # traverse). So the rule is: for every CRITICAL check, walk the absolute paths its command names
    # and report the ones outside the plan's reads+writes. A warning, not an error: a path can be
    # world-readable and legitimately outside the declaration, and the failure it produces is already
    # visible as `smoke.critical`. This names the CAUSE while that names the symptom.
    _reach_blocked = _smoke_paths_outside_reach(k)
    if _reach_blocked:
        # SAY WHETHER THE CHECK IS FAILING, BECAUSE THE WARNING ASSERTED IT WITHOUT ASKING. The
        # sentence claimed a failure it had not observed, naming paths that
        # exist and are world-readable, which is why the checks naming them PASS. MEASURED
        # 2026-11-24: 6 paths outside the declaration behind `(global)/model gateway`, that check
        # `critical` and `ok`, with 0 of 32 critical checks failing -- so the warning claimed a
        # failure that was not happening, in a sentence that sent the reader to
        # `holon isolation apply --force`. The round-23 measurement this rule exists for (two checks
        # blocked their departments) is the case where it earns its keep; a declaration gap alone is
        # a latent risk, and a warning that overstates it is the round-146 shape -- a reader who
        # runs the named fix and sees nothing change stops trusting the finding.
        # COLLECT THE FINDINGS, BECAUSE `_smoke_findings` RETURNS NOTHING. It appends through
        # `add`, so passing a no-op `add` and reading the return value yielded None -- and
        # `_failing` was therefore ALWAYS empty, which made `_claim` the constant "every check
        # that names one is passing today". That is the round-182 defect (a warning asserting
        # what it never observed) reintroduced one layer in, by the fix written to remove it.
        _seen: list = []
        _smoke_findings(k, lambda sev, chk, msg: _seen.append((sev, chk)))
        _failing = {chk for sev, chk in _seen if sev == "error"}
        _now_failing = [b for b in _reach_blocked
                        if b.split("/", 1)[1].split(":")[0] in _failing] if _failing else []
        _claim = ("a check that names one IS failing now" if _now_failing else
                  "every check that names one is passing today, because the paths are readable; "
                  "the risk is latent, and it becomes real the moment one stops being")
        add("warning", "smoke.reach",
            f"{len(_reach_blocked)} path(s) a critical smoke check names are outside the declared "
            f"reach ({_claim}): "
            + "; ".join(_reach_blocked[:4])
            + (f" -- and {len(_reach_blocked) - 4} more" if len(_reach_blocked) > 4 else "")
            + ". `holon isolation apply --force` after declaring the root, or edit the check's command")
    try:
        with isolation.connect(k.isolation["broker"], timeout=5):
            parts["broker"] = True
    except isolation.IsolationError as e:
        add("error", "isolation.broker", f"{e}: agents cannot reach the organization (systemctl --user start "
            "holon-broker)")
        return parts
    # REACHABLE IS NOT CURRENT. The check above passed for 5.6 days while the broker served a
    # contract that predated the `repair` stage -- it had been running since 11-17 and `repair`
    # entered `contract.SPECS` on 11-18 -- so every repair submission came back
    # `unknown stage 'repair'`, the run was marked failed, and the estate recorded a cluster of
    # `result_landed` incidents whose cause was a stale PROCESS rather than a wrong file. Nothing
    # in the tree was wrong, which is why nine rounds of file-level fixes did not clear it.
    try:
        running = isolation.broker_code_version(k.isolation["broker"], timeout=10)
    except (isolation.IsolationError, OSError):
        return parts          # the reachability check already said what is wrong
    parts["broker_stages"] = running.get("stages") or []
    missing = sorted(set(vocab.STAGES) - set(running.get("stages") or []))
    if missing:
        add("error", "isolation.broker_stale",
            f"the broker is running code that does not know the stage(s) {', '.join(missing)}: it has "
            f"been up since before they existed, so every {missing[0]} submission is refused with "
            f"'unknown stage' and the run is recorded as a failed hand-in. Restart it "
            f"(`systemctl --user restart holon-broker`) -- the tree is correct, the PROCESS is old"
            + (f"; pid {running.get('pid')}" if running.get("pid") else ""))
    # AND THE WHOLE TREE, NOT ONLY THE STAGES. Round 78's detector compared stages, which caught a
    # broker that predated the `repair` stage and missed one that predated a change to the FAILURE
    # CLASSIFIER -- `_close_run` runs in the broker, so a rule-order fix in `failure.py` waits on a
    # restart exactly as a new stage does. Measured live 2026-11-23: a classifier fix committed at
    # 01:01 UTC had not applied at 01:03 because the broker had been up since 04:32 the previous
    # evening, and every check said the broker was current.
    #
    # The fingerprint answers the question the stage list cannot: is this process running the tree I
    # am reading? A mismatch is an error naming the restart, because it is otherwise invisible --
    # the code on disk is correct and the behaviour is not.
    _mine = running.get("code") or {}
    _theirs = None
    try:
        _theirs = isolation.code_fingerprint()
    except Exception:                                          # pragma: no cover - defensive
        _theirs = None
    if _mine.get("digest") and _theirs and _mine.get("digest") != _theirs.get("digest"):
        add("error", "isolation.broker_stale",
            f"the broker is running a DIFFERENT TREE than this one (its code digest "
            f"{_mine['digest'][:12]}… over {_mine.get('files')} files, this tree "
            f"{_theirs['digest'][:12]}… over {_theirs.get('files')}): a rule, a stage or a fix "
            f"committed since it started is not in effect for anything that runs through the broker, "
            f"including the failure classifier that names why each run failed. Restart it "
            f"(`systemctl --user restart holon-broker`) — the tree is correct, the PROCESS is old"
            + (f"; pid {_mine.get('pid')}" if _mine.get("pid") else ""))
    if running.get("stages") and not running.get("annotation_repair"):
        add("error", "isolation.broker_stale",
            "the broker predates the annotation repair: a malformed `learnings` or `proposals` entry "
            "still voids the whole submission rather than being dropped. Restart it "
            "(`systemctl --user restart holon-broker`)")
    return parts


def _dispatch_liveness(k, add) -> dict:
    """Is the WORK happening? The clock has a check; the work did not.

    Measured live 2026-11-12, twice in one change of mine: first a query named `t.lane` with no
    table alias `t`, then a guard iterated a STAGE STRING and so asked for stages
    `r,e,s,e,a,r,c,h`. The second stopped EVERY dispatch in the instance for an hour. For that
    hour the clock ticked, every schedule still read live, the doctor was silent, the backup ran,
    and the work did not happen: 246 crashes in `execution/runtime/dispatch.log`, and not one
    guard noticed -- because that file had no consumer at all.

    So the outcome of every dispatch is a ROW (migration 0022), and this is the check that reads
    it. Two questions, and they are different:

      1. Did a dispatch CRASH?          -- it said so.
      2. Did a dispatch DIE SILENTLY?    -- it never said anything, and it never claimed a run.

    The second is the one that catches what the first cannot: an OOM kill, a SIGKILL, a crash in
    the interpreter itself -- the child cannot report its own death. The heartbeat writes the
    dispatch row BEFORE it spawns the child precisely so that "it started and never reported" is
    a fact the ledger holds rather than an absence nobody can see.
    """
    facts = {"crashed": 0, "dead": 0, "last_run": None}
    # A dispatch's outcome is written when it CLAIMS, which takes seconds. A dispatch that has
    # not reported after a quarter of an hour never reached the claim: it died on the way.
    dead_after = (datetime.now(timezone.utc) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    # THE WINDOW IS THE CONSTANT `gc` DECLARES, NOT A SECOND COPY OF IT. `gc` takes a floor of
    # that many hours precisely because this check reads the dispatch ledger's last window; the
    # two were the same number written twice, and the constant's own comment said so while
    # nothing read it.
    from holon.integrity import gc as _gc
    crash_window = (datetime.now(timezone.utc)
                    - timedelta(hours=_gc.DISPATCH_LIVENESS_HOURS)).strftime(
                        "%Y-%m-%dT%H:%M:%S.%fZ")
    # The two questions are asked of DIFFERENT populations, and that matters. A crash is a recent
    # event -- an old crash is history, and the incident it opened has already been dealt with. A
    # dead dispatcher is an OLD row with nothing in it: it is found by age, so the window that
    # finds recent crashes would have skipped it entirely.
    for r in k.wconn.execute(
            "SELECT id, outcome, why, spawned_at FROM dispatches WHERE outcome IN ('crashed','spawn_failed') "
            "AND spawned_at>? ORDER BY spawned_at DESC LIMIT 50", (crash_window,)).fetchall():
        facts["crashed"] += 1
        facts["last_crash"] = r
    for r in k.wconn.execute(
            "SELECT id, spawned_at FROM dispatches WHERE finished_at IS NULL AND spawned_at<? "
            "ORDER BY spawned_at DESC LIMIT 50", (dead_after,)).fetchall():
        facts["dead"] += 1
        facts["last_dead"] = r
    if facts["crashed"]:
        last = facts.get("last_crash")
        add("error", "dispatch.crashed",
            f"{facts['crashed']} dispatch(es) crashed in the last 2 hours -- the AOS is not doing its work, and the "
            f"schedule's own failure counter never saw it (the child died before it could report). The last one: "
            f"{last['why'] or last['outcome']} (dispatch {last['id']}, spawned {last['spawned_at']}). The traceback is "
            f"in {k.home.runtime_dir / 'dispatch.log'}")
    if facts["dead"]:
        last = facts.get("last_dead")
        add("error", "dispatch.dead",
            f"{facts['dead']} dispatch(es) started and never reported an outcome, and never claimed a run: the "
            f"dispatcher died before it could do anything (an OOM kill, a SIGKILL, or a crash in the interpreter "
            f"itself -- it cannot report its own death). The heartbeat writes the dispatch before it spawns the "
            f"child, so this is a fact, not an absence. The last one: dispatch {last['id']}, spawned "
            f"{last['spawned_at']}. Look for the spawn in {k.home.runtime_dir / 'dispatch.log'}")
    # The newest dispatch that actually claimed work: the AOS's own proof that the work happened.
    row = k.wconn.execute(
        "SELECT max(finished_at) FROM dispatches WHERE outcome='dispatched' AND run_id IS NOT NULL").fetchone()
    facts["last_run"] = row[0] if row else None
    return facts


def _dispatchable_backlog(k, held_ids) -> tuple[list[str], int]:
    """Of the ready stages, which are FREE of the breaker and REACHABLE from an enabled schedule.

    Returns `(free_ids, reachable_count)`. Extracted so the decision can be driven directly: a
    fixture that arranges "work waiting but nothing to dispatch" has to build a schedule, a run, a
    dispatch and a fresh stage, and every one of those touches a schema constraint -- which is how
    the first version of this guard came to be testing the fixture instead of the rule.

    WHY TWO POPULATIONS AND NOT ONE. `aos.up` asked "is work waiting?" and treated any ready stage
    as evidence the estate should have claimed a run. Measured live 2026-11-24: 795 ready stages,
    of which 244 were held by the circuit breaker and 551 had no schedule behind them at all. A
    dispatch is built FROM a schedule, so work with no schedule is not stalled work -- it is work
    waiting for an EMPLOYEE to claim it, which is a different mechanism with a different liveness
    signal. Counting all three as one number made the check read "the AOS is not whole" while every
    mechanism was working, and `Incident: doctor reports aos.up` was opened 27 times off it.
    """
    # TWO QUERIES, NOT 2N+2. The per-stage form this replaced asked the parent and the
    # reachability join once per free stage -- ~2,700 sequential queries on a live board of
    # ~1,400 ready stages, measured at ~30 s of every doctor pass (2026-12-11). The same
    # answer is the set of work ids any enabled schedule has ever dispatched a run for,
    # computed once and intersected in Python.
    #
    # `runs.task_id` names the STAGE a run executed, never the work -- so reachability is
    # asked of the work's own stages: a stage is reachable when a SIBLING stage of the same
    # work has run under an enabled schedule. The first version joined on the stage id
    # itself, matched nothing, returned 0 for every input -- and the doctor went quiet for
    # the wrong reason, which is the failure mode this ledger records most often: a guard
    # that passes with the rule deleted.
    #
    # `s.enabled` sits in the JOIN, not fetched per row: the per-stage version read
    # `SELECT s.enabled ... LIMIT 1` and took whatever dispatch row SQLite happened to
    # return first, so a work reachable through BOTH an enabled and a disabled schedule
    # was a coin flip. Any enabled schedule reaching the work is what "reachable" means.
    rows = k.wconn.execute(
        "SELECT id, coalesce(parent_id, id) FROM tasks "
        "WHERE status='ready' AND stage IS NOT NULL").fetchall()
    free = [(tid, work_id) for tid, work_id in rows if tid not in held_ids]
    reached = {r[0] for r in k.wconn.execute(
        "SELECT DISTINCT coalesce(st.parent_id, st.id) FROM dispatches d "
        "JOIN schedules s ON s.id = d.schedule_id AND s.enabled "
        "JOIN runs r ON r.id = d.run_id JOIN tasks st ON st.id = r.task_id")}
    return ([tid for tid, _ in free],
            sum(1 for _, work_id in free if work_id in reached))


def _aos_up(k, add, parts: dict, work: dict) -> None:
    """ONE question: is the AOS up?

    The reboot inventory was sound -- the tick timer enabled, the broker `Restart=always`, the
    runner a system unit with `Restart=always`, `Linger=yes`, the daily backup at 19:37 UTC -- and
    the AOS did survive a reboot. But nothing ASKED. The doctor covers the runner's answer, the
    broker's reach and the clock's freshness, each on its own, and it runs when a human runs it
    (or every 30 minutes on the heartbeat, which is how a crash reaches the Chair at all).

    The question this check asks is the one a person asks after a reboot: is it WHOLE? Four
    parts, and the finding names the part that is down -- because "a reboot that comes back
    half-up is indistinguishable from one that came back whole, until a person notices the work
    stopped".

    The work part is conditional on there being work to do: an empty board is not a fault, and a
    check that called it one would be the next instrument that lies.
    """
    from datetime import datetime as _dt
    down = []
    stamp = k.home.root / ".clock" / "last_tick"
    # AN ABSENT STAMP IS NOT A DEAD CLOCK. The same rule `heartbeat.stale` follows: an instance
    # that has never ticked has no stamp, and that is not a fault -- it is an instance that has
    # not started. Only a stamp that EXISTS and is old says the clock stopped. (This check
    # failed its own guard on the first run: it called a fresh test instance's missing stamp a
    # dead clock, and the healthy-instance test caught it.)
    clock_ok = True
    if stamp.exists():
        try:
            age_min = (time.time() - int(stamp.read_text().strip())) / 60
            clock_ok = age_min <= 6
        except (OSError, ValueError):
            clock_ok = False
        if not clock_ok:
            down.append("the clock is not ticking (see heartbeat.stale)")
    if not parts.get("runner") and k.isolation:
        down.append("the runner does not answer (see isolation.runner)")
    if not parts.get("broker") and k.isolation:
        down.append("the broker does not answer (see isolation.broker)")
    waiting = k.wconn.execute(
        "SELECT count(*) FROM tasks WHERE status='ready' AND stage IS NOT NULL").fetchone()[0]
    last = work.get("last_run")
    work_ok = True
    if waiting and last:
        try:
            age_min = (_dt.now(timezone.utc) - _dt.strptime(last, "%Y-%m-%dT%H:%M:%S.%fZ").replace(
                tzinfo=timezone.utc)).total_seconds() / 60
        except ValueError:
            age_min = 0
        work_ok = age_min <= 90
        if not work_ok:
            # A BREAKER-HELD BOARD IS NOT A STALLED ONE. This check read "no run claimed recently"
            # as "the AOS is not whole", but a dispatch that finds only breaker-held work is
            # REFUSED, by design, and recorded as a refusal -- so a board where every ready stage
            # is held produces exactly the same silence as a dead estate. MEASURED LIVE
            # 2026-11-24: 27,050 refused dispatches against 1,287 dispatched, ~240 an hour from 75
            # schedules, every one saying "the only work it could claim is held by the circuit
            # breaker" -- and `Incident: doctor reports aos.up` had been opened **27 times** off
            # the back of it. The breaker doing its job was being reported as an outage, and each
            # report cost a human intervention to dismiss.
            #
            # So ask the question the check means: is there work that COULD run? Held work is
            # counted by the breaker's own gate table, and work the breaker does not hold is work
            # the estate is failing to reach.
            held = 0
            try:
                held = k.wconn.execute(
                    "SELECT count(DISTINCT subject_key) FROM automation_gates "
                    "WHERE state IN ('gated', 'probing')").fetchone()[0]
            except Exception:
                held = 0
            # ASK THE BREAKER, do not re-derive its rule. A first version matched `work:<id>`
            # against the gate table by hand and reported 778 of 795 stages runnable, because
            # `gated_task_ids` also holds work through its schedule and template subjects -- the
            # same reader-vs-writer split this ledger has recorded a dozen times, committed by the
            # fix itself. The breaker is the authority on what it holds.
            try:
                held_ids = set(breaker.gated_task_ids(k.wconn))
            except Exception:
                held_ids = set()
            free, reachable = _dispatchable_backlog(k, held_ids)
            if reachable:
                down.append(f"work is waiting ({waiting} ready stages: {reachable} reachable from an "
                            f"enabled schedule, {len(free) - reachable} with no schedule to dispatch "
                            f"them) but the last dispatch claimed a run {int(age_min)} minutes ago")
            # else: nothing dispatchable is outstanding. Held work and work with no schedule are
            # both accounted for, and neither is an outage -- so say nothing and let the check pass.
    if down:
        add("error", "aos.up",
            "the AOS is not whole: " + "; ".join(down) + ". A reboot that comes back half-up is "
            "indistinguishable from one that came back whole until a person notices the work stopped.")

def _lifecycle_coverage(k, add) -> None:
    """Every automation this instance runs has a lifecycle row -- and every row's ref resolves.

    THE IDENTITY SPACES, BECAUSE GETTING THIS WRONG DESTROYS DATA. `automation_lifecycle` keys:

        operation   by the SCHEDULE id (sch_...), because that is what an operator enables and
                    disables. `lifecycle.subject_key_for` translates it to `template:<template_id>`
                    through the schedules row -- so a schedule id is the CORRECT ref, and treating
                    it as an orphan deletes every valid operation row.
        wake        by the schedule id, and a wake IS a schedule.
        adopted     by the adopted row's id, which subject_key_for translates to `adopted:<unit>`.

    The first version of this check joined operations on `tasks.id` and reported 62 of 62 valid
    schedule-keyed rows as orphans, with a companion `--prune-orphans` that would have deleted them.
    The round-55 review caught it before it ran. The rule it broke is the oldest one in this record:
    **a reader must ask what its writer records**, and here the writer is `subject_key_for`.

    A WARNING, not an error: the estate is fully declared, and a warning that cried wolf over 62
    valid rows would be worse than silence. This fires when the estate is genuinely ungoverned.
    """
    conn = getattr(k, "wconn", None)
    if conn is None:
        return
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if "automation_lifecycle" not in tables:
            return
        undeclared: dict[str, int] = {}
        orphaned: dict[str, int] = {}
        if "schedules" in tables:
            # An operation is declared by its SCHEDULE. A recurring schedule with no row is the
            # real gap; a recurring TASK with no row is not, because tasks are not what is keyed.
            # Cancelled/disabled schedules are skipped: law 4 cancels rather than deletes.
            undeclared["operation"] = conn.execute(
                "SELECT count(*) FROM schedules s "
                "WHERE s.template_id IS NOT NULL AND NOT EXISTS ("
                "  SELECT 1 FROM automation_lifecycle l "
                "  WHERE l.kind='operation' AND l.ref=s.id)").fetchone()[0]
            undeclared["wake"] = conn.execute(
                "SELECT count(*) FROM schedules s WHERE s.kind='wake' AND NOT EXISTS ("
                "  SELECT 1 FROM automation_lifecycle l "
                "  WHERE l.kind='wake' AND l.ref=s.id)").fetchone()[0]
            # A wake row naming a NON-wake schedule is a row naming the wrong thing, which is the
            # same defect as a missing one.
            orphaned["wake"] = conn.execute(
                "SELECT count(*) FROM automation_lifecycle l JOIN schedules s ON s.id=l.ref "
                "WHERE l.kind='wake' AND s.kind <> 'wake'").fetchone()[0]
            orphaned["wake"] += conn.execute(
                "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='wake' "
                "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)").fetchone()[0]
            orphaned["operation"] = conn.execute(
                "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='operation' "
                "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)").fetchone()[0]
        if "adopted_automations" in tables:
            undeclared["adopted"] = conn.execute(
                "SELECT count(*) FROM adopted_automations a WHERE NOT EXISTS ("
                "  SELECT 1 FROM automation_lifecycle l "
                "  WHERE l.kind='adopted' AND l.ref=a.id)").fetchone()[0]
            orphaned["adopted"] = conn.execute(
                "SELECT count(*) FROM automation_lifecycle l WHERE l.kind='adopted' "
                "AND NOT EXISTS (SELECT 1 FROM adopted_automations a WHERE a.id=l.ref)"
                ).fetchone()[0]
        # A row with a kind nobody reads, or an empty ref, is invisible to every per-kind count.
        # That is the point of counting it here rather than trusting the three queries above.
        orphaned["unknown"] = conn.execute(
            "SELECT count(*) FROM automation_lifecycle l "
            "WHERE l.kind NOT IN ('operation','wake','adopted') OR l.ref IS NULL OR trim(l.ref)=''"
            ).fetchone()[0]
        # A declared row at `proposed` is declared but NOT RUNNING: `declare()` starts there and a
        # proposed automation does not fire. Counting only NOT EXISTS calls an estate of stopped
        # automations perfectly clean.
        stopped = conn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE state='proposed'").fetchone()[0]
    except Exception:
        return          # a read that cannot run is not this check's finding
    parts = []
    if any(undeclared.values()):
        detail = ", ".join(f"{v} {k}" for k, v in undeclared.items() if v)
        parts.append(f"{sum(undeclared.values())} automation(s) with no lifecycle row ({detail})")
    if any(orphaned.values()):
        detail = ", ".join(f"{v} {k}" for k, v in orphaned.items() if v)
        parts.append(f"{sum(orphaned.values())} row(s) naming a subject that no longer exists "
                     f"({detail})")
    if stopped:
        parts.append(f"{stopped} row(s) at proposed, which is declared but NOT firing")
    # READY TO FLIP, SAID WHERE THE CHAIR LOOKS. A `testing` row whose dossier is proved is exactly
    # what may be flipped to production, and until round 90 nothing could produce one -- so 125
    # automations sat at testing with 0 proved and no surface distinguished them. The sweep now
    # proves them from their own successful runs (round 90), and the count is reported here because
    # this is the check that reaches the Chair without anyone running a command.
    #
    # It is a count, not a list: the list is `holon lifecycle list`, which marks each proved row.
    # And it is NOT a finding -- a proved automation waiting for a decision is the lifecycle working,
    # not a defect, so it rides along in the coverage line rather than opening an incident.
    try:
        _ready = k.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE state='testing' AND probed=1"
        ).fetchone()[0]
        _testing = k.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE state='testing'"
        ).fetchone()[0]
        if _ready:
            parts.append(f"{_ready} of {_testing} testing automation(s) have a PROVED dossier and may "
                         f"be flipped to production (`holon lifecycle list` marks them; the flip is "
                         f"`holon lifecycle promote <ref>` and it is the Chair's)")
    except Exception:
        pass
    if parts:
        # THE ADVICE BELONGS TO THE CLAUSE THAT RAISED IT, not to every clause in the line.
        # Measured live 2026-11-23: all 178 automations were declared and 0 were undeclared, yet the
        # readiness clause still ended with "declare them (`holon lifecycle adopt` reports, then
        # --apply --then-testing writes) before enabling the flags" -- advice for a problem that no
        # longer existed, bolted onto a sentence about how many dossiers are proved. A reader would
        # conclude 178 rows need declaring. The same shape as every wrong-cause defect in this
        # ledger: a message that names a remedy for a condition the line does not describe.
        add("warning", "lifecycle.coverage",
            "; ".join(parts)
            + (". The lifecycle governs code, not this instance -- declare them "
               "(`holon lifecycle adopt` reports, then --apply --then-testing writes) before "
               "enabling the flags in the design record"
               if any(undeclared.values()) else ""))
def _db_lock_contention(k, add) -> None:
    """Warn when writes are contending for the single-writer lock (Wave 1).

    The kernel accumulates lock-wait counters per process and the heartbeat flushes
    them to `settings`; this reads the last flush. A single write that waited past
    `[db] lock_contention_ms`, or more than `[db] lock_contention_busy` busy writes,
    is the early signal that a sweep is holding the write lock across slow I/O -- the
    exact failure the 3-phase `classify_failures` split removed. A fresh instance with
    no flush yet reads nothing and stays silent.
    """
    from holon.core import db as dbmod
    snap = dbmod.read_contention(k.wconn)
    if not snap:
        return
    cfg = (k.config.get("db") or {})
    max_ms = float(cfg.get("lock_contention_ms", 1000) or 0)
    busy_max = int(cfg.get("lock_contention_busy", 200) or 0)
    worst = float(snap.get("max_wait_ms", 0.0) or 0.0)
    busy = int(snap.get("busy_events", 0) or 0)
    if max_ms and worst > max_ms:
        add("warning", "db.lock_contention",
            f"a write waited {worst:.0f} ms for the write lock (threshold {max_ms:.0f} ms) since the "
            f"last heartbeat: a sweep is holding the lock across slow I/O, and a concurrent CLI write "
            f"will fail with `database is locked`. Keep file reads outside write transactions")
    elif busy_max and busy > busy_max:
        add("warning", "db.lock_contention",
            f"{busy} writes contended for the write lock (threshold {busy_max}) since the last "
            f"heartbeat: the single-writer discipline is being pressed. Keep file reads outside "
            f"write transactions and batches short")


def _code_dirty(add) -> None:
    """The running kernel is a git working tree with uncommitted changes (2026-11-14).

    The launcher on this host is a symlink into the checkout (`bin/holon` sets PYTHONPATH to the
    checkout root), and the heartbeat timer runs it every two minutes. So an edit that has not been
    tested, linted or committed is live in production within one tick -- and nothing said so. The
    failure is silent in the direction that costs the most: a half-finished change imports cleanly,
    runs, and if it raises, the tick dies and takes dispatch, retros, incidents and the backup with
    it (`_metric_breaches` already records that a dead heartbeat is one plausible line away).

    An ERROR, not a warning: `_doctor` escalates only errors, and a warning here is a warning nobody
    reads -- the exact shape of the 26 mute checks this same audit found. It names the count and the
    command, because the fix is the operator's: commit, or point the launcher at a release.

    Untracked files are counted apart. They cannot shadow an import the kernel makes unless they sit
    inside `holon/`, so the message says which of the two it is rather than crying wolf about a
    scratch file.
    """
    import subprocess
    root = _distribution_root()
    if not (root / ".git").exists():
        return          # an installed package, not a checkout: there is no tree to be dirty
    try:
        r = subprocess.run(["git", "status", "--porcelain", "--untracked-files=normal"],
                           cwd=str(root), capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return          # git missing or hung is not this check's finding
    if r.returncode:
        return
    tracked = [ln for ln in r.stdout.splitlines() if ln and not ln.startswith("??")]
    untracked = [ln for ln in r.stdout.splitlines() if ln.startswith("??")]
    shadowing = [ln for ln in untracked if ln[3:].startswith("holon" + os.sep)]
    # A file outside `holon/` is not code the kernel can import, so it cannot be an untested edit
    # going live on the next tick -- which is the whole finding. Counting it made this check cry
    # wolf: measured live 2026-11-16, a scratch `.html` at the repo root was the ONLY thing dirty
    # and `code.dirty` raised an error whose stated remedy ("commit it") was wrong for a scratch
    # file. This docstring has promised the split since the check was written; the code did not do it.
    if not tracked and not shadowing:
        return
    add("error", "code.dirty",
        f"the heartbeat runs this working tree ({root}) and it has {len(tracked)} uncommitted change"
        f"{'' if len(tracked) == 1 else 's'}"
        + (f" and {len(shadowing)} untracked inside hol/, where they can shadow an import"
           if shadowing else "")
        + " — an untested, unlinted edit is live in production on the next tick. Commit it, or point "
          "the launcher at a release (`git status --porcelain` names them)")


def _runs_a_holon_command(body: str) -> bool:
    """Does this unit's body actually INVOKE a `holon` executable?

    MEASURED 2026-11-24: the test was `"holon " in body or "/holon/" in body`, and the second
    alternative matched any path under the instance root -- so all five adopted units that run
    `python .../holon/departments/<dept>/scripts/<x>.py` were reported as "runs a `holon`
    command", which is false. The finding is "this WORK is in the wrong tier"; a script that
    happens to live under the instance root is not a `holon` command, and the remedy the message
    names (`holon operation add`) does not apply to it.
    """
    return re.search(r"(?:bin/holon|(?:^|[\s='\"(])holon)\s+[a-z]", body or "") is not None


def _smoke_findings(k, add):
    """The smoke loop, guarded against the boundary's own dead runner (found on the live
    activation, 2026-10-26: with the boundary configured and the runner not serving, every
    kernel `_exec` goes through `isolation.run`, the call raised and `holon doctor` exited 1
    with a raw IsolationError — the one instrument that must survive every deployment state,
    dying on exactly the state it exists to name, and the heartbeat's doctor phase would have
    crashed with nothing about the cause on any surface). A dead runner is `isolation.runner`'s
    finding, reported by the probe half; the smoke half reports that the checks could not run
    rather than taking the whole doctor down with them."""
    try:
        results = k.smoke_results()
    except sqlite3.OperationalError as e:
        add("warning", "smoke.unreachable", f"the smoke checks could not be read: {e}")
        return
    except RuntimeError as e:   # IsolationError extends RuntimeError; OSError rides inside it
        add("warning", "smoke.unreachable",
            f"the smoke checks could not run — the isolated runner does not answer ({e}). "
            "The boundary is half-built: `holon isolation plan` names the root step that starts it.")
        return
    # Read-only mode serves a stale cache rather than re-running (G6, 2026-10-30: re-running
    # would write, and `--mode ro` is the promise that nothing does). A stale reading is a fact
    # and is labelled; an ABSENT cache is a silence, and a silence that closes is not a reading
    # -- the 2026-10-16 row's own lesson applied to a finding. Name it either way, so the
    # operator of a read-only probe knows which of the two they are looking at.
    if getattr(k, "readonly", False):
        raw = k._setting("smoke")
        if not raw:
            add("warning", "smoke.unreadable",
                "the smoke checks were not run and no previous result is cached — this doctor ran "
                "read-only, so it could not record any. Without --mode ro, or after one tick, "
                "these findings appear.")
        else:
            # A served cache is a reading with a date on it, and the date was the part that went
            # missing. Measured 2026-11-15: `doctor` took 0.70 s on a fresh cache and 48.70 s on a
            # two-day-old one, with byte-identical findings and no timestamp in the text or the
            # JSON -- so an agent that read `doctor` as "the live state" was sometimes reading a
            # two-day-old smoke verdict, and nothing in the answer said which. The read-only door
            # serves a stale cache deliberately (re-running writes, and `--mode ro` promises it
            # will not), which makes the age the one fact that cannot be inferred.
            ts = k.smoke_verdict_ts()
            if ts:
                add("warning", "smoke.verdicts",
                    f"the smoke findings below were measured at {ts}, not just now — this doctor ran "
                    "read-only, so it served the cache instead of re-running the checks. `holon smoke` "
                    "re-runs them (and writes the cache); `holon --mode ro doctor` never will.")
            else:
                # **A SERVED CACHE IS ALWAYS LABELLED, DATED OR NOT.** The branch above keyed on the
                # timestamp EXISTING rather than on a cache being served, so a cache whose payload
                # carries no `ts` produced no finding at all: the doctor handed back rows it had not
                # measured and said nothing. Proven with a control 2026-11-16 -- a cache with rows
                # and no `ts` yielded zero `smoke.*` findings, the same cache with a `ts` yielded
                # `smoke.verdicts` -- which is the defect the row above was written to close,
                # surviving one input over. An undatable cache is reported as exactly that: the age
                # is unknown, which is a different fact from "stale" and a more honest one.
                add("warning", "smoke.verdicts",
                    "the smoke findings below were served from a cache that records no timestamp, so "
                    "how old they are cannot be read — this doctor ran read-only and did not re-run "
                    "the checks. `holon smoke` re-runs them and dates the answer; `holon --mode ro "
                    "doctor` never will.")
    for r in results:
        # A RETIRED CHECK IS REPORTED AS RETIRED. `run_smoke` marks one `ok=None, retired=True`
        # (shape: `exit_code=None, seconds=0.0`), and the line below tested `if not r["ok"]` -- so
        # None read as falsy and this arm emitted `smoke.critical`, an ERROR. The printer was fixed
        # in `4904c03` and this arm was never touched: the same sibling gap this session has found
        # five times, one arm wired and its mirror not.
        # MEASURED LIVE 2026-11-26: 8 retired checks declared, one of them reported as
        # "failed (exit None) after 0s of a 30s budget" -- an error that opens an incident and
        # reaches the Chair on every tick, for a check the operator marked gone.
        if r.get("retired"):
            add("info", "smoke.retired",
                f"{r['dept'] or 'org'}: {r['name']} is retired -- {(r.get('tail') or '')[:200]}")
            continue
        if not r["ok"]:
            # How long it took, against the budget it was given. The smoke runner already
            # measures both (`run_smoke` records `seconds`; the check declares `timeout`), and the
            # doctor was showing neither — so a check that flaps read as a check that is simply
            # broken. Measured live on 2026-11-06: the `model gateway` probe budgets itself at
            # 60 s inside a 120 s check, the route's median is ~50 s, and the finding said
            # "failed" with no number, so the one fact that explains the flap was the one fact the
            # doctor dropped. A duration against the budget is the measurement; the binary was
            # the flap.
            took = f" after {r['seconds']:g}s" if r.get("seconds") is not None else ""
            budget = f" of a {r['timeout']:g}s budget" if r.get("timeout") else ""
            # G14 (2026-11-04): a check whose command names no tree inside the department's own
            # reach is a check about somewhere else, and its failure is not this organization's
            # error. Measured on the live instance: 12 of `career-pipeline`'s 20 checks run
            # scripts that live in the operator's other stack, six failed, and the incident they
            # opened sat on the Chair's board from 2026-10-30 with nothing on this side able to
            # close it. It is still reported -- as a warning, not an error -- because silencing a
            # failing department's infrastructure would be the worse defect, and because the
            # import that declared these checks is A's own to fix.
            if r["critical"] and r.get("elsewhere"):
                add("warning", "smoke.elsewhere",
                    f"{r['dept'] or 'org'}: {r['name']} failed (exit {r['exit_code']}){took}{budget}, and its "
                    f"command names no tree in that department's reach -- this check is not about a system "
                    f"this organization operates"
                    + (f": {r['tail'][-200:]}" if r["tail"] else "")
                    + " -- fix it in the pool that declared it, or widen that department's reach on purpose")
                continue
            add("error" if r["critical"] else "warning", "smoke.critical" if r["critical"] else "smoke.check",
                f"{r['dept'] or 'org'}: {r['name']} failed (exit {r['exit_code']}){took}{budget}"
                + (f" — {r['reason']}" if r["reason"] else "") + (f": {r['tail'][-200:]}" if r["tail"] else "")
                + (" — its agents wait until it passes" if r["critical"] else ""))
    for c in _smoke_dead_subjects(k):
        add("warning", "smoke.dead_subject",
            f"{c.get('dept') or 'org'}: {c['name']} names only paths that no longer exist "
            f"({(c.get('cmd') or '')[:120]}) — every absolute path it references is gone and at "
            "least one's parent directory moved with it, so the check measures a relocated "
            "subject and can never pass. Retire it (`retired = true`) or repoint it; until then "
            "a critical one keeps its department's agents waiting on a ghost")


def _smoke_dead_subjects(k) -> list[dict]:
    """Declared, non-retired smoke checks whose subject tree has moved.

    The discriminator is the PARENT, not the leaf: `test -f ~/.config/x/token.json` failing on a
    missing token is the check doing its job (the parent `tokens/` exists), while
    `python3 ~/projects/foo/scripts/health.py` under a deleted `foo/` is a check measuring a
    subject that relocated -- measured live 2026-12-05, `my-projects/oss-growth` was gone and
    two of its critical checks gated the department forever. A warning, not a retirement: the
    kernel cannot know whether the subject moved or was deleted on purpose.
    """
    from holon.integrity import hostcheck
    out = []
    try:
        checks = k.smoke_checks()
    except Exception:
        return out
    for c in checks:
        if c.get("retired"):
            continue
        cmd = hostcheck._expand(c.get("cmd") or "", holon_home=str(k.home.root))
        # A PATH= export is a colon-joined LIST, and the regex sees it as one path -- split the
        # way `_unit_paths` does, or every check that exports PATH reads as a moved subject.
        paths = sorted({piece for m in hostcheck._PATH_RE.finditer(cmd)
                        for piece in m.group(1).split(":")})
        paths = [p for p in paths if p.startswith("/") and not p.startswith(hostcheck.PSEUDO)]
        dead = [p for p in paths if hostcheck._dead(p)]
        # A moved subject leaves dead paths whose PARENT is gone too; a live check probing for a
        # file that should exist leaves dead LEAVES under live parents. Flagging needs a moved
        # path and no leaf-dead ones, so `test -f <token>` and a half-moved command both stay quiet.
        moved = [p for p in dead if not Path(p).parent.exists()]
        leaf_dead = [p for p in dead if Path(p).parent.exists()]
        if moved and not leaf_dead:
            out.append(c)
    return out


def _approve_sla_hours(k) -> int:
    """`[work] approve_sla_hours`, the Chair's window. 0 is off, and off is the default."""
    try:
        return int((k.config.get("work") or {}).get("approve_sla_hours") or 0)
    except (TypeError, ValueError):
        return 0


def _plan_queue(k) -> list[dict]:
    """Every plan waiting at `approve`, straight from the work store.

    NOT `holon plan queue --json` through a subprocess: the doctor already holds the connection, and
    a subprocess per check is how a 4.5-second doctor becomes a 20-second one. The rows the CLI
    renders are the same rows this reads; the row shape is `_approve_age`'s own contract.
    """
    try:
        rows = k.wconn.execute(
            "SELECT t.id, t.title, t.stage, t.status, t.dept_id, t.created_at, "
            "t.approver, t.requested_by, t.parent_id FROM tasks t "
            "WHERE t.stage IN ('approve','plan','verify') AND t.status IN ('ready','waiting') "
            "ORDER BY t.created_at").fetchall()
    except Exception:
        return []
    return [dict(r) for r in rows]


def _approve_age(k, add) -> None:
    """W-2. A department's approvals that sit past their window are ESCALATED by age.

    MEASURED 2026-11-26: all 23 waiting plans sat in ONE department, oldest 2026-11-22, and
    nothing anywhere said so. The 2026-11-25 architecture round named approve-queue starvation the
    top bottleneck and listed its causes: no criticality key, no parent walk, no authority scope,
    no notification, no escalation SLA. This is the last of those five, and the cheapest.

    THE WINDOW IS THE CHAIR'S, AS ALWAYS. `[work] approve_sla_hours` is off by default for the
    same reason `[memory] review_days` is: the window is a judgment about how fast this
    organization's world moves, so the machinery ships and a person names the number. An unset
    window stays silent -- a check that fires on a zero nobody configured would fire on the backlog
    the day it landed, which is the blast-radius trap in reverse.
    """
    hours = _approve_sla_hours(k)
    if not hours:
        return
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)
    rows = _plan_queue(k) or []
    worst: dict[str, tuple[float, dict]] = {}
    for row in rows:
        raw = str(row.get("created_at") or "")
        if not raw:
            continue
        try:
            at = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        except ValueError:
            continue
        if at.tzinfo is None:
            at = at.replace(tzinfo=timezone.utc)
        age = (now - at).total_seconds() / 3600.0
        if age < hours:
            continue
        key = str(row.get("dept_id") or "")
        if key not in worst or age > worst[key][0]:
            worst[key] = (age, row)
    for key, (age, row) in sorted(worst.items(), key=lambda kv: -kv[1][0]):
        add("warning", "approve.age",
            f"dept:{key} has had an approval waiting for {age:.0f}h (the window is {hours}h): "
            f"{row.get('title') or row.get('id') or 'a plan'}, requested by "
            f"{row.get('requested_by') or 'the org'} — the row is in `holon plan queue --approver "
            f"{row.get('approver') or 'chair'}`")


def _schema_behind(k, add) -> None:
    """`db.schema_behind`: the checkout is ahead of the database, and every WRITABLE command is
    refusing until `holon migrate` runs.

    MEASURED LIVE 2026-12-07 (estate-integrity consolidation): pending migration 0043 made every
    `holon` command — `doctor`, `status`, `schedule list`, `task show`, `lint` — refuse with
    `SchemaBehind`, so health visibility went blind at exactly the moment it was needed. Read-only
    diagnostics now open `mode=ro` and answer anyway (this check included); this finding is what
    tells the operator the answers are coming from a skewed schema and that writes are dead.
    An ERROR, not a warning: until `holon migrate` runs, the estate cannot write — that is the
    outage class R7 exists to prevent, and it deserves the severity the heartbeat escalates.
    """
    from holon.core import db as _db
    behind = []
    for conn, name in ((k.wconn, "work"), (k.mconn, "memory")):
        try:
            pending = _db.pending(conn, name)
        except Exception:
            continue                      # a store that cannot be read reports elsewhere
        if pending:
            shown = ", ".join(pending[:3]) + ("…" if len(pending) > 3 else "")
            behind.append(f"{name}: {shown}")
    if behind:
        add("error", "db.schema_behind",
            "the database is behind this checkout (" + "; ".join(behind) + ") — every writable "
            "command refuses with SchemaBehind until `holon migrate` runs (it snapshots first); "
            "read-only diagnostics still answer, which is how this finding exists at all")


def _approval_starvation(k, add) -> None:
    """`approval.starvation`: works an approve stage pushed to `needs_input` because nobody's
    seat ever decided — the queue-rot class `approve.age` cannot see (that check fires on a
    window the Chair configures; this one fires on the ROT, which needs no window).

    MEASURED LIVE 2026-12-07: `tsk_01M944SGD23CJRJMA4AT4S2WE3`, a `risk=low` script operation,
    sat ~24h in a delegated-approval queue until the expiry sweep retired it — a scheduled job
    that silently never existed. `aged_approvals`/`expire_stale_approvals` do the moving; this
    check names what they moved, recurring operations first, because a starved operation is a
    promise the schedule made and the org broke.
    """
    try:
        rows = [dict(r) for r in k.wconn.execute(
            "SELECT w.id, w.title, w.blocked_reason, w.recurring, w.updated_at, "
            "       (SELECT count(*) FROM tasks c WHERE c.parent_id = w.id AND c.recurring = 1) AS recurring_children "
            "FROM tasks w WHERE w.status = 'needs_input' "
            "  AND (w.blocked_reason LIKE '%approval%' OR w.blocked_reason LIKE '%approve%')")]
    except sqlite3.Error:
        return                                # a schema without the columns reports elsewhere
    if not rows:
        return
    recurring = [r for r in rows if r["recurring"] or r["recurring_children"]
                 or str(r["title"] or "").startswith("Operation:")]
    others = [r for r in rows if r not in recurring]
    named = recurring + others
    shown = "; ".join(f"{r['title'] or r['id']}" for r in named[:5])
    more = f"; and {len(named) - 5} more" if len(named) > 5 else ""
    sev = "error" if recurring else "warning"
    add(sev, "approval.starvation",
        f"{len(named)} work(s) sit in needs_input because an approval outlived its seat "
        f"({len(recurring)} recurring operation(s))" + (f": {shown}{more}" if shown else "")
        + ". A starved approval is a decision the org promised and never made — replan it "
          "(`holon task answer`/`replan`), widen the approver's authority, or — for the "
          "risk=low script class — arm `[governance] operation_auto_approve` (BYLAWS §6)")


def _redundancy_sweep(k, add) -> None:
    """F4 (2026-12-05 audit): THE REDUNDANCY SWEEP RUNS ON THE HEARTBEAT NOW.

    Three readers each detect their own layer's duplicates — `skills.Library.duplicates()` (a
    skill tailored in two departments), `bylaws.units.audit()` (two units claiming one
    `function`), and `automations.duplicate_groups()` (one job firing twice) — and
    `plugins.consolidate` joins them under one rule. None of them had a cadence consumer: the
    only callers were the manual `holon skill audit` / `holon cap audit` /
    `holon plugin consolidate` commands, so agent-minted duplicate skills and units were never
    surfaced between hands-on runs. Doctor already runs on the heartbeat, so the joined report
    becomes one warning per non-empty layer. Every row stays a CANDIDATE — the same judgement
    `consolidate`'s docstring insists on — and a layer that cannot be read is reported, not
    skipped, for the same reason.
    """
    try:
        from holon.capabilities.plugins import consolidate as _consolidate
        red = _consolidate(k)
    except Exception as e:  # noqa: BLE001 — a sensor that cannot read reports, never disappears
        red = {"rows": {}, "unmeasured": [{"source": "plugins.consolidate",
                                           "reason": f"{type(e).__name__}: {e}"}]}
    for u in red.get("unmeasured") or []:
        add("warning", "redundancy.unmeasured",
            f"the {u.get('source', 'redundancy')} reader could not be measured "
            f"({u.get('reason', 'no reason recorded')}) — that layer's duplicates are unknown, "
            "not absent")
    for layer, found in (red.get("rows") or {}).items():
        if not found:
            continue
        names = ", ".join(str(r.get("name") or r.get("function") or r.get("purpose")
                              or r.get("kind") or r)[:60] for r in found[:4])
        add("warning", "redundancy.duplicate",
            f"{len(found)} {layer} duplicat{'y' if len(found) == 1 else 'ies'} candidate(s): "
            f"{names}{' …' if len(found) > 4 else ''} — each is a candidate, not a verdict; "
            "`holon plugin consolidate` shows the full groups")


def _telegram_surface(k, add) -> None:
    """Every configured Telegram surface: messages ARRIVE and buttons WORK, or this is an error.

    WHY THIS IS A DOCTOR CHECK AND NOT A SMOKE PROBE. The instance already declares a
    `telegram-surface` health probe, and it is not this surface: it runs
    `capabilities/telegram/bin/surface-probe.sh` against `~/.config/holon/loo.env` and the
    COMMUNITY bot (`ip_hermesvps_bot`, the LOO group), a different bot on a different code path.
    Nothing anywhere checked the dashboard adapter -- the surface that actually carries the
    digest to the Chair's phone and takes their approve/reject taps.

    THAT SILENCE HAS A COST, and it is asymmetric. The kernel runs `[notify] command`, which is
    `python3 <checkout>/adapters/telegram/holon_telegram.py deliver` -- a SEPARATE short-lived
    process. The long-running `holon-telegram-dashboard.service` exists only to answer taps. So
    if the unit dies, messages KEEP ARRIVING while every button silently stops working: the
    Chair is shown work, taps Approve, and nothing happens, forever, with no signal anywhere.
    Measured on the live host 2026-11-18: `grep -rn holon-telegram-dashboard` across the repo
    returned nothing. The surface was undocumented in code and unchecked in health.

    BOTH SURFACES, NOT ONE (D-4, 2026-11-25). The split gave the instance a second unit,
    `holon-telegram-conversational.service`, and this check kept probing with no `--surface` --
    so it asked about the dashboard and called the result "the surface". The conversational bot
    is the half the operator TALKS to: if it dies, the digest still arrives, every button still
    works, and nothing anywhere says the conversation is gone. So the probe, the unit and the
    stale-code check all run once per surface, and the conversational rows appear only when
    `[conversational] enabled` is true -- an instance that does not run it must not carry a
    permanent error for a unit it never installed.

    Three things are verified per surface, and each maps to a real failure:

    1. THE TOKEN ANSWERS. A revoked or rotated token makes every send fail while the adapter
       exits 1 and the kernel records the failure -- correct, but the cause is one `getMe` away
       and invisible on a phone.
    2. THE BUTTONS HAVE A CONSUMER. The serve unit must be active. This is the asymmetric case
       above and the reason the check is an error rather than a warning.
    3. THE RENDERER STILL UNDERSTANDS THE KERNEL. The renderer restates kernel enums as data
       (it cannot import `holon`) and the cross-seam test holds them together. It runs here,
       against the live checkout: a kernel change that adds a digest kind and leaves the renderer
       behind is a breaking change that DISABLES the upgraded functionality, and this is the hard
       blocker that says so at the tick rather than at the next audit. It is one property of the
       distribution, so it runs once rather than per surface.
    """
    import subprocess
    root = _distribution_root()
    adapter = root / "adapters" / "telegram" / "holon_telegram.py"
    if not adapter.exists():
        return          # this checkout does not ship the surface; nothing to check

    surfaces = [("dashboard", "holon-telegram-dashboard.service")]
    try:
        conv = (k.config.get("conversational") or {})
    except Exception:
        conv = {}
    if conv.get("enabled"):
        surfaces.append(("conversational", "holon-telegram-conversational.service"))

    for surface, unit in surfaces:
        _telegram_one_surface(k, add, surface, unit, adapter, subprocess)

    # 3. the renderer still agrees with the kernel, run against the live checkout
    if not (root / "tests" / "test_tg_render.py").exists():
        add("error", "telegram.contract",
            "the renderer's cross-seam test is missing (tests/test_tg_render.py), so a kernel "
            "vocabulary change can leave the surface rendering stale words with no gate")
        return
    try:
        r = subprocess.run(["python3", "-m", "unittest", "tests.test_tg_render"],
                           cwd=str(root), capture_output=True, text=True, timeout=300,
                           env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        if r.returncode:
            tail = (r.stderr or r.stdout or "").strip().splitlines()
            add("error", "telegram.contract",
                "the renderer no longer agrees with the kernel — a digest kind, a status word or a "
                "budget changed and the surface now renders stale or wrong text: "
                + (tail[-1] if tail else "the cross-seam test failed"))
    except (OSError, subprocess.SubprocessError):
        pass            # the test runner being absent is not a surface finding


def _telegram_one_surface(k, add, surface: str, unit: str, adapter, subprocess) -> None:
    """One surface's token, poller and unit. The per-surface half of the check above.

    `surface` is in every message because two units now share the check names: "the poller is
    wedged" is actionable only when the reader knows WHICH bot's poller, and a doctor that says
    "the dashboard" about the conversational unit sends the operator to the wrong service.
    """
    import json as _json
    import sys as _sys
    # 1 + 1b. THE ADAPTER ANSWERS FOR ITSELF. Doctor used to re-derive the token from its own
    # list of paths and probe Telegram directly. That is two resolutions of "the token", and the
    # live outage lived in the gap between them: doctor verified the bot its own search found,
    # the digest left on a different bot, and a dead poller on the live one was invisible to the
    # only check that existed to catch it (measured 2026-11-23: both pollers stopped for 43 h,
    # every green). `holon_telegram.py probe --json` reports the token it will really use, who
    # Telegram says it answers as, and whether anything holds its one allowed long-poll.
    probe_home = ""
    for attr in ("root", "home"):
        val = getattr(k, attr, None)
        if val is not None:
            probe_home = str(getattr(val, "root", val))
            break
    probe = None
    try:
        env = {**os.environ}
        if probe_home:
            env["HOLON_HOME"] = probe_home
        r = subprocess.run([_sys.executable, str(adapter), "--surface", surface,
                            "probe", "--json"],
                           capture_output=True, text=True, timeout=30, env=env)
        parsed = _json.loads((r.stdout or "").strip() or "{}")
        # A PAYLOAD THAT IS NOT AN OBJECT IS A PROBE THAT DID NOT WORK. The adapter's contract is
        # one JSON object; anything else -- an exit code, a traceback one line long, an empty
        # stdout -- means the adapter could not answer, and reading `.get` off it would raise
        # inside `doctor.run`, taking the whole report down over a check that is supposed to make
        # the report more honest.
        if not isinstance(parsed, dict):
            raise ValueError(f"probe returned {type(parsed).__name__}, not an object")
        probe = parsed
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        add("warning", "telegram.unreachable",
            f"the {surface} surface's own probe could not be run: {type(e).__name__}: {e}")
    if probe is not None:
        who = (probe.get("bot") or {}).get("username") or ""
        source = probe.get("token_source") or "—"
        beat = probe.get("heartbeat") or {}
        age = beat.get("age_s")
        if not probe.get("token"):
            add("error", "telegram.token",
                f"the {surface} surface has no bot token — the adapter resolved none, so every "
                "send fails and the reader receives nothing. It looks in, in order: "
                "$TELEGRAM_BOT_TOKEN, the per-surface file, the checkout's placeholder, "
                "~/.config/holon/telegram.json, $HOLON_HOME/telegram.json")
        else:
            for line in (probe.get("errors") or []):
                if str(line).startswith("getMe"):
                    add("error", "telegram.token",
                        f"Telegram rejected the {surface} surface's token ({source}): "
                        f"{str(line).split(':', 1)[-1].strip()[:160]}")
                elif str(line).startswith("getUpdates"):
                    # A 409 MEANS ANOTHER PROCESS HOLDS THIS TOKEN'S ONE LONG-POLL (B-4).
                    # Ours is `beat.pid`, so the reader is told which process is NOT the
                    # consumer and where to look for the one that is.
                    add("warning", "telegram.unreachable",
                        f"the {surface} surface's inbox could not be read: "
                        f"{str(line).split(':', 1)[-1].strip()[:160]}"
                        + (f" (this surface's own pid is {beat.get('pid') or 'unknown'}, so "
                           f"another process holds the token's one allowed long-poll)"
                           if "Conflict" in str(line) or "409" in str(line) else ""))
                elif str(line).startswith("getWebhookInfo"):
                    add("warning", "telegram.unreachable",
                        f"the {surface} surface's webhook state could not be read: "
                        f"{str(line).split(':', 1)[-1].strip()[:160]}")
                elif str(line).startswith("webhook"):
                    add("warning", "telegram.poller",
                        f"the {surface} surface's token has a webhook URL set "
                        f"({str(line).split(':', 1)[-1].strip()[:160]}): updates go to the "
                        "webhook, not the long-poll serve")
        if probe.get("token") and age is not None and age > 180:
            # THE PROBE'S OWN PULSE, AND THE CHECK THAT WOULD HAVE CAUGHT THE 43-HOUR OUTAGE.
            # The serve writes a heartbeat every poll, including a failed one, so a pulse older
            # than three minutes means the loop is not turning. `systemctl is-active` cannot see
            # this: a unit whose `getUpdates` never returns is active, and its journal's last
            # line looks exactly like a clean stop.
            add("error", "telegram.poller",
                f"the {surface} poller is WEDGED: it last beat {age:g}s ago (pid "
                f"{beat.get('pid') or 'unknown'}, {beat.get('errors') or 0} consecutive errors)"
                + (f", last error: {str(beat.get('last_error'))[:160]}" if beat.get("last_error")
                   else "")
                + f". Nothing is reading {surface}'s updates. Restart it: `systemctl --user "
                  f"restart {unit}`")
        elif beat.get("errors"):
            add("warning", "telegram.poller",
                f"the {surface} poller is running but failing: {beat.get('errors')} consecutive "
                f"errors, last: {str(beat.get('last_error'))[:160]}")
        # A SURFACE WHOSE TURNS NEVER REACH THE READER IS DEGRADED, NOT HEALTHY. The adapter
        # counts them (`agent_failures`) and the count was written with no reader, so a dead
        # agent was invisible here while the ledger claimed otherwise (F-7). A flood wait is the
        # same shape one layer out: the surface is rate-limited, which is not a fault but is not
        # health either.
        # THE UPTIME, READ AT LAST (R-2). `started` was written on every beat and read by
        # nothing; a surface that has been up for days while the code changed is the shape B-2
        # names, and the operator is the one who finds it.
        _started = float(beat.get("started") or 0)
        _up = (time.time() - _started) / 3600.0 if _started else 0.0
        if _up >= 6:
            add("warning", "telegram.uptime",
                f"the {surface} poller has been up {_up:.1f}h; if the adapter changed since, it "
                f"is running old bytes -- restart it (`systemctl --user restart {unit}`)")
        _failed = int(beat.get("agent_failures") or 0)
        if _failed:
            add("warning", "telegram.agent",
                f"the {surface} surface lost {_failed} agent turn(s) since it started: the reader "
                f"was offered the picker instead of an answer. The reason is in the unit's journal "
                f"(`journalctl --user -u {unit}`)")
        _flood = int(beat.get("flood_waits") or 0)
        if _flood:
            add("warning", "telegram.flood",
                f"the {surface} surface has been rate-limited {_flood} time(s) since it started: "
                f"Telegram refused pieces and the adapter waited and resent them")
        # A SINGLE "free" SAMPLE IS NOT PROOF, AND THIS FIRED ON A COIN FLIP. MEASURED 2026-11-23:
        # the serve's long-poll holds for 25 s of every cycle, so an instant getUpdates lands in the
        # gap between polls about half the time -- eight probes in a row returned
        # `free held free held free held free held`, while the serve's own heartbeat showed
        # `errors: 0` and a 15 s pulse. The doctor opened an ERROR on every "free" half: "every
        # button on every digest is dead", which was false, on the Chair's own surface.
        #
        # The heartbeat is the designed liveness signal -- written on every poll, including a failed
        # one (that is what caught the 43-hour outage). So "free" only means nothing is consuming
        # when the heartbeat does NOT prove the loop is turning: either it is stale (the WEDGED
        # branch above owns that) or it is missing (a poller that never started).
        _alive = age is not None and age <= 180 and not beat.get("errors")
        if probe.get("poller") == "free" and not _alive:
            add("error", "telegram.poller",
                f"NOTHING is consuming {surface}'s inbox: the surface's own getUpdates answered "
                f"normally for @{who or 'this token'} (from {source}), so no process holds its one "
                "allowed long-poll. Messages reach Telegram and are never read. Check "
                f"`systemctl --user status {unit}` and its journal.")

    # 2. is anything answering this surface's taps?
    try:
        r = subprocess.run(["systemctl", "--user", "is-active", unit],
                           capture_output=True, text=True, timeout=15)
        state = (r.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        state = ""
    if state != "active":
        # An ERROR, not a warning: the digest still arrives, so from the phone the failure looks
        # like nothing at all. Only the buttons are dead, and they are how the Chair approves work.
        add("error", "telegram.unit",
            f"the {surface} surface is DOWN: {unit} is '{state or 'not running'}'. "
            + ("Messages still reach the Chair but NOTHING answers their taps: [notify] is a "
               "separate process, so every button silently does nothing. " if surface == "dashboard"
               else "Nothing answers a sentence in a thread: the conversation is gone while the "
                    "dashboard keeps working. ")
            + f"Start it: `systemctl --user start {unit}`")

    # 4. the serve runs the code that is on disk. A long-running serve loaded
    # holon_telegram.py into memory at start; an edit since -- a peer's commit, a
    # hotfix -- is live for fresh `deliver` processes and NOT for the serve, so the
    # buttons keep running old code with no signal anywhere. Measured 2026-11-20:
    # the serve ran Nov-19 code for a day while three rounds of button fixes
    # shipped under it; every tap was consumed and every answer was built by the
    # old code. systemd read "active", and no check existed.
    try:
        r = subprocess.run(["systemctl", "--user", "show", unit, "-p", "MainPID", "--value"],
                           capture_output=True, text=True, timeout=15)
        pid = (r.stdout or "").strip()
        if pid.isdigit():
            # /proc/<pid>/stat field 22 is the process start in clock ticks since boot.
            # The comm field can contain spaces, so split after the last ')'.
            with open(f"/proc/{pid}/stat") as f:
                fields = f.read().rsplit(") ", 1)[-1].split()
            start_ticks = int(fields[19])      # field 22 overall, index 19 after the comm field
            with open("/proc/uptime") as f:
                uptime_s = float(f.read().split()[0])
            hz = os.sysconf("SC_CLK_TCK")
            import time as _time
            started = _time.time() - uptime_s + start_ticks / hz
            # EVERY module beside the entry point, not a hand-kept pair. Measured 2026-11-24: the
            # list was `(holon_telegram.py, render.py)` while the adapter had FOUR modules, so a
            # change to `threads.py` or `answers.py` left the serve stale with the doctor reporting
            # FRESH -- a guard blind to half the surface it exists to watch, which is worse than no
            # guard because it reports healthy over a real defect. A new module must not be able
            # to escape this check by the accident of being added after the list was written.
            modules = sorted(adapter.parent.glob("*.py"))
            newer = [p.name for p in modules
                     if p.exists() and p.stat().st_mtime > started]
            if newer:
                add("error", "telegram.serve",
                    f"the {surface} serve is running STALE code: the process started before "
                    f"{' and '.join(newer)} was last modified, so every fix since is live for the "
                    "`deliver` process and NOT for this one. Restart it: `systemctl --user "
                    f"restart {unit}`")
    except (OSError, ValueError, subprocess.SubprocessError):
        pass            # no /proc, no systemd, or no serve process: covered above


def _notion_mirror(k, add) -> None:
    """The Chair's Notion mirror: is it running, and is it succeeding?

    The mirror is a long-running service in its own right (`adapters/notion/holon_notion.py`),
    and until this check it had no liveness at all — the broker has one (`isolation.broker`
    connects to it), the mirror had none. Measured live on 2026-11-07: it had logged an error on
    **every one of its 4,355 passes since 2026-10-13** (a 404 on a data source the instance's
    `notion.json` names), and no check, no incident and no message said so. Twenty-five days of
    a broken mirror, invisible.

    Two findings, because they are two different problems: a mirror that has STOPPED (its
    liveness stamp is stale) and a mirror that RUNS AND FAILS (its recent log rows are all
    errors). The stamp is the kernel's own `.clock/last_tick` pattern, so the mirror proves it
    is alive the way the heartbeat does; the log is the mirror's own record of how it went.
    """
    cfg = k.home.root / "adapters" / "notion" / "notion.json"
    db = k.home.root / "adapters" / "notion" / "sync.db"
    if not cfg.exists():
        return   # Notion is not configured on this instance: nothing to report
    stamp = k.home.root / "adapters" / "notion" / ".clock" / "last_tick"
    if stamp.exists():
        try:
            age_min = (time.time() - int(stamp.read_text().strip())) / 60
        except (ValueError, OSError):
            age_min = None
        if age_min is None:
            add("warning", "notion.mirror",
                "the Notion mirror's liveness stamp (adapters/notion/.clock/last_tick) is unreadable: it "
                "should hold one integer, the unix seconds of the mirror's last pass")
        elif age_min > 15:
            add("warning", "notion.mirror",
                f"the Notion mirror's last pass was {int(age_min)} minutes ago: it is not running, so the "
                "Chair's page is not being kept in step with the organization")
    elif not db.exists():
        add("warning", "notion.mirror",
            "Notion is configured but the mirror has never run (no adapters/notion/sync.db, no liveness stamp)")
    # **NO STAMP IS NOT THE SAME AS NO MIRROR.** The two branches above left one state unexamined:
    # the config exists, the sync db exists, and no liveness stamp was ever written. Nothing fired
    # -- so a mirror that DIED (process gone, stamp never written) read exactly like one that is
    # running and erroring, and the Chair was told "fix the 404" while the truth was "this service
    # has not run since Sunday". Measured 2026-11-16 on the live instance: notion.json present,
    # sync.db present with 44,145 log rows, `.clock/` absent, newest log row 4 days old -- and the
    # only finding was the error-rate one below. The log the function opens three lines further
    # down already carries the answer, so ask it rather than adding a second clock.
    else:
        try:
            conn = connect(db, readonly=True)
            newest = conn.execute("SELECT max(ts) FROM log").fetchone()
            conn.close()
        except sqlite3.Error:
            newest = None          # the log block below reports the unreadable case with detail
        ts = (newest[0] if newest else None)
        if ts:
            try:
                stamp_at = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
                if stamp_at.tzinfo is None:
                    stamp_at = stamp_at.replace(tzinfo=timezone.utc)
                age_min = (datetime.now(timezone.utc) - stamp_at).total_seconds() / 60
            except ValueError:
                age_min = None   # an unparseable stamp is the log block's business, not this one
            if age_min is not None and age_min > 15:
                add("warning", "notion.mirror",
                    f"the Notion mirror has not run since {ts} ({int(age_min)} minutes ago) and wrote no "
                    "liveness stamp: the last pass is old, so the Chair's page is not being kept in step "
                    "with the organization")
    if not db.exists():
        return
    try:
        conn = connect(db, readonly=True)
        rows = conn.execute("SELECT ts, kind, detail FROM log ORDER BY ts DESC LIMIT 20").fetchall()
        conn.close()
    except sqlite3.Error as e:
        add("warning", "notion.mirror", f"the Notion mirror's log could not be read ({e}); the mirror's health "
            "is unknown")
        return
    if not rows:
        add("warning", "notion.mirror", "the Notion mirror has logged nothing: it is not running")
        return
    errors = [r for r in rows if r["kind"] == "error"]
    if errors and len(errors) == len(rows):
        # An ERROR, not a warning. The heal loop opens an incident only on `severity ==
        # "error"`, so a mirror failing every pass as a warning was invisible to the one
        # surface that reaches the Chair: measured 2026-11-20, the notion unit had
        # crash-looped 7,000+ times over eight days and never once opened an incident -- the
        # only trace was item #41 of 93 on the health screen. The "has not run since" branch
        # above stays a warning (a quiet mirror is not yet a failing one).
        # SAY WHEN, NOT ONLY THAT. MEASURED LIVE 2026-11-23: the mirror's newest log row was
        # 2026-11-12 -- ELEVEN DAYS old -- and this message read "is failing on every pass", present
        # tense, as though it were failing now. A reader checking the unit finds it stopped, then has
        # to reconcile "failing" with "not running", and the reconciliation is the whole diagnosis.
        # The 20 rows are a HISTORY of one outage, not a live signal, and the sentence has to say
        # which it is looking at. `age_min` is already computed above for the liveness branch.
        _last = str(errors[0]["ts"] or "")
        add("error", "notion.mirror",
            f"the Notion mirror is failing on every pass: {len(errors)} errors in its last {len(rows)} log "
            f"rows"
            + (f", newest {age_min:.0f} minutes ago ({_last[:19]}) -- this is the log of a STOPPED "
               f"mirror, not a live one; the liveness stamp above says whether it is running"
               if age_min is not None else "")
            + f" — {errors[0]['detail'][:180]}")


def cold_start(k) -> list[dict]:
    """Is this instance actually stood up, or merely installed?

    `holon doctor` answers "is the state consistent". A cold install answers a different
    question -- "is there an organisation here that can work?" -- and a green doctor on an
    EMPTY instance says nothing about it: measured 2026-11-14, a fresh `holon init` reports
    one department, zero employees and no findings but `isolation.off`. So an operator who
    stops at the doctor's exit code has been told the install is clean, which is true, and
    that the organisation runs, which is not.

    Every check here is a fact the cold start has to produce before the first dispatch means
    anything, and each one names the command that produces it.
    """
    out: list[dict] = []

    def add(severity: str, check: str, message: str) -> None:
        out.append({"severity": severity, "check": check, "message": message})

    w = k.wconn
    one = lambda sql, *a: w.execute(sql, a).fetchone()  # noqa: E731

    # 1. the boundary: without it a body runs as the kernel user, with the Chair's reach
    if not k.isolation:
        add("error", "coldstart.isolation",
            "the agent boundary is not configured ([isolation] agent_user is unset): bodies "
            "would run as the kernel's own user. Run `holon isolation plan`, then "
            "`sudo sh $HOLON_HOME/isolation/setup.sh`, then `holon isolation apply --force`")
    elif not (k.home.root / "isolation" / "setup.sh").exists():
        add("error", "coldstart.isolation",
            "the boundary is configured but `isolation/setup.sh` was never written: run "
            "`holon isolation plan` (as the kernel's user) and then the script, as root")

    # 2. departments: a seat for every stage the schedules need
    depts = one("SELECT count(*) FROM departments WHERE status='active'")
    if not depts or not depts[0]:
        add("error", "coldstart.departments",
            "no active department: nothing to dispatch to. Import or create one "
            "(`holon dept create` / `holon venture import`)")

    # 3. people: a stage nobody performs fires into a void
    emps = one("SELECT count(*) FROM employees WHERE status IN ('active','probation')")
    if not emps or not emps[0]:
        add("error", "coldstart.employees",
            "no active employee: every claim is refused for want of a body. Hire one "
            "(`holon hr hire`), or the schedules will fire into nothing")

    # 4. the timer: a kernel nobody ticks does nothing
    if not (k.home.root / "execution" / "runtime").is_dir():
        add("warning", "coldstart.runtime",
            "the runtime directory is missing: has the kernel ever run here?")

    # 5. the board: the dispatch path end to end. A cold instance that has never dispatched
    #    has never been shown to work -- the ledger is the only proof, so name its absence.
    row = one("SELECT count(*) FROM dispatches")
    if not row or not row[0]:
        add("warning", "coldstart.dispatches",
            "the dispatch ledger is empty: the heartbeat has never run here, so nothing has "
            "proved the tick reaches a body. Start the timer and wait one cadence "
            "(`systemctl --user start holon-tick.timer`)")
    else:
        done = one("SELECT count(*) FROM dispatches WHERE outcome='dispatched'")
        if not done or not done[0]:
            add("error", "coldstart.dispatches",
                f"{row[0]} wake(s) recorded and none dispatched: the tick runs but no work "
                "reaches a body. `holon dispatches` names why each was refused")

    # 6. the backup: the org exists nowhere else, so an uncovered tree is a missing copy
    from holon.integrity import backup as _backup
    unnamed = _backup.unnamed_trees(k)
    if unnamed:
        add("error", "coldstart.backup",
            f"{', '.join(unnamed)}/ is instance state no backup rule carries: take a backup "
            "before anything else writes there, or the tree is not in the copy")

    # 7. the watchdog: the N-1 survivor. A heartbeat install whose out-of-tick watchdog unit
    #    is missing has NO instrument that survives a wedged or dead tick -- the exact gap that
    #    let the 2026-11-23 outage reach nobody. This is a STATIC config check (is the unit
    #    installed and enabled?), so the in-tick doctor can raise it while the tick is alive; a
    #    dead tick cannot, which is why the unit must exist in the first place.
    if shutil.which("systemctl"):
        _tick = subprocess.run(["systemctl", "--user", "is-enabled", "holon-tick.timer"],
                               capture_output=True, text=True)
        if _tick.stdout.strip() == "enabled":
            _wd = subprocess.run(["systemctl", "--user", "is-enabled", "holon-watchdog.timer"],
                                 capture_output=True, text=True)
            if _wd.stdout.strip() != "enabled":
                add("error", "watchdog.present",
                    "the heartbeat timer is enabled but `holon-watchdog.timer` is not: nothing "
                    "survives a wedged or dead tick to raise the alarm (the N-1 gap that let the "
                    "2026-11-23 outage reach nobody). Install the watchdog unit: "
                    "`systemctl --user enable --now holon-watchdog.timer`")
    return out


def _unit_command_text(r: dict) -> str | None:
    """The text of the unit that actually carries the command, or None when there is none to read.

    A timer names a service through `Unit=`; without it the service is the same name with a
    `.service` suffix. Both are read, because a timer may carry `ExecStart` itself (a `Type=oneshot`
    timer does not, but a malformed one might).
    """
    from holon.execution import automations as _auto
    base = (_auto._systemd_user_dir() if r.get("backend") == "systemd-user"
            else Path.home() / ".config" / "systemd" / "user")
    name = r["ref"].split(":", 1)[-1]
    candidates = []
    timer = base / name
    if timer.is_file():
        try:
            for line in timer.read_text(errors="replace").splitlines():
                if line.startswith("Unit="):
                    candidates.append(base / line.split("=", 1)[1].strip())
                    break
        except OSError:
            pass
    candidates.append(base / (timer.stem + ".service"))
    if timer.is_file():
        candidates.append(timer)
    for c in candidates:
        if c.is_file():
            try:
                return c.read_text(errors="replace")
            except OSError:
                continue
    return None


def _fts_blind(c, limit: int = 40) -> list[str]:
    """Item ids a MATCH cannot find, sampled.

    For each sampled item, take its longest word and look for it in the index; a hit that does not
    include this item's rowid means the index has no entry for it. Sampling rather than scanning:
    the check runs on every heartbeat, and a full scan of a large store is a cost the gate cannot
    carry -- but a blind row found in the sample is still a real finding, and the message names it.
    """
    import re as _re
    import sqlite3

    rows = c.execute(
        "SELECT rowid, id, content FROM items WHERE superseded_by IS NULL "
        "AND content IS NOT NULL ORDER BY rowid LIMIT ?", (limit,)).fetchall()
    blind: list[str] = []
    for r in rows:
        words = _re.findall(r"[A-Za-z0-9]{5,}", r["content"] or "")
        if not words:
            continue
        token = max(set(words), key=len)
        try:
            hits = {h[0] for h in c.execute(
                "SELECT rowid FROM items_fts WHERE items_fts MATCH ? LIMIT 200", (token,))}
        except sqlite3.OperationalError:
            return []      # a query error is not evidence that anything is blind
        if r["rowid"] not in hits:
            blind.append(r["id"])
    return blind


def _memory_structural(k, add) -> None:
    """The five structural memory checks. Every one has a single right answer."""
    c = k.mconn

    # 1. search is not blind to anything. This is a SEARCH probe, not a count: measured while
    #    writing it, `SELECT count(*) FROM items_fts` and `SELECT rowid FROM items_fts` both still
    #    report the row after an insert that BYPASSED the triggers, and FTS5's own 'integrity-check'
    #    passes too -- only a MATCH proves whether the index can actually find the row. An external-
    #    content FTS table answers structural questions with the content table's shape, so the one
    #    question that matters has to be asked as a query.
    blind = _fts_blind(c)
    if blind:
        add("error", "memory.fts_parity",
            f"memory.db: {len(blind)} item(s) are not findable by search ({', '.join(blind[:5])}) "
            f"-- the index is out of step with the table; rebuild with "
            f"INSERT INTO items_fts(items_fts) VALUES('rebuild')")

    # 2. nothing may supersede itself, and no two items may supersede each other. A cycle makes
    #    `live_items` empty for that pair and every reader treats both as dead.
    for r in c.execute("SELECT id FROM items WHERE superseded_by = id"):
        add("error", "memory.supersede_cycle", f"{r[0]} supersedes itself")
    for r in c.execute("SELECT a.id, b.id FROM items a JOIN items b ON b.superseded_by = a.id "
                       "WHERE a.superseded_by = b.id"):
        add("error", "memory.supersede_cycle", f"{r[0]} and {r[1]} supersede each other")

    # 3. no dangling links. A link is (from_ref, to_ref, rel) with refs like `mem:<id>`;
    #    a ref that resolves to nothing is a claim in the graph with no object.
    for r in c.execute("SELECT from_ref, to_ref, rel FROM links").fetchall()[:200]:
        for ref in (r["from_ref"], r["to_ref"]):
            if not ref.startswith("mem:"):
                continue
            exists = c.execute("SELECT 1 FROM items WHERE id=?", (ref[4:],)).fetchone()
            if not exists:
                add("error", "memory.dangling_link",
                    f"link {r['rel']} names {ref}, which is not an item")
                break

    # 4. plaintext secrets. The write-side scrub runs at the door every writer uses; this check
    #    exists for what got in before it, and for a row written by a path that skipped it.
    from holon.integrity.metrics import plaintext_secrets

    for s in plaintext_secrets(c)[:20]:
        add("error", "memory.plaintext_secret",
            f"{s['item_id']} ({s['scope']}) still holds a credential shape ({s['shape']})")

    # 5. the rendered bundle within its budget. A bundle over budget is a truncation waiting to
    #    happen, and the truncation is silent: the reader gets a brief that is quietly short.
    try:
        from pathlib import Path

        cm = Path(k.home.root) / "execution" / "context.md"
        if cm.exists():
            size = cm.stat().st_size
            budget = int(k.config["memory"].get("steering_chars", 6000) or 0)
            cap = max(budget * 4, 40_000)  # a byte ceiling, not a character one: UTF-8 costs more
            if size > cap:
                add("warning", "memory.context_oversize",
                    f"context.md is {size} bytes against a {cap}-byte ceiling")
    except (OSError, ValueError):
        pass


def _host(k, add) -> None:
    """The systems the kernel RUNS ON: units, timers, launchers (2026-12-01).

    This is the one check that reads the host rather than the instance, and it exists because the
    estate proved the gap: 10 failed user units, 37 dead references across 203 unit files, and
    three units `active (running)` whose `ExecStart` named a path a reorganisation had moved.
    `systemctl is-active` said green about all three; their next restart was where they died.

    THE FINDING CARRIES ITS OWN FIELDS (`subject`, `path`), not only a sentence, because the heal
    layer's job is to replace the dead reference and a message is not a machine-readable fact. A
    check that can only describe a fault leaves the fixing to a body that has to re-read the unit.
    """
    from holon.integrity import hostcheck
    widen = bool((k.config.get("healing") or {}).get("host_units"))
    try:
        found = hostcheck.scan(k, all_units=widen)
    except Exception as e:      # a host that cannot be read must not silence the rest of doctor
        add("warning", "unit.scan", f"the host's units could not be read: {type(e).__name__}: {e}")
        return
    for f in found:
        add(f["severity"], f["check"], f["message"],
            subject=f.get("subject"), path=f.get("path"), key=f.get("key"))


def _capability_reach(k, add, acl_cache: dict | None = None) -> None:
    """Agent-uid reach over pooled capability dirs and declared unit entry points.

    `admit` checks at creation; this sweeps what predates the gate or was made by
    hand. The failure it catches is the parent-ACL trap: a `default:user:<agent>:---`
    entry stamps `---` on new children, the child's own mode looks valid, and every
    agent-side open fails 'Permission denied' naming the file rather than the ACL.
    Pooled dirs are path-addressed (`--x` traverse is the blessed shape), so a pool
    dir itself needs `x`; a declared command/health entry point needs `rx`.
    """
    agent = (k.isolation or {}).get("agent_user")
    if not agent:
        return
    from holon.integrity import admit as _admit
    cache = acl_cache if acl_cache is not None else {}

    def _emit(path: Path, need: str) -> None:
        try:
            findings = _admit.agent_reach_findings(path, agent, need=need, acl_cache=cache)
        except Exception:
            return          # a probe that cannot run must not silence the sweep
        for f in findings:
            add("error", "isolation.reach", f["message"], where=f.get("where"))

    caps = k.home.root / "capabilities"
    if caps.is_dir():
        for d in sorted(caps.iterdir()):
            if d.is_dir() and not d.is_symlink():
                _emit(d, "x")
    # Declared entry points: absolute-path tokens in the command/health strings
    # (scripts named as arguments count too), else the resolved executable.
    try:
        from holon.bylaws import units as units_mod
        manifests, _problems = units_mod.load(k.home)
    except Exception:
        manifests = {}
    seen: set[str] = set()
    for m in (manifests or {}).values():
        for s in (m.get("services") or []):
            for key in ("command", "health"):
                cmd = (s.get(key) or "").strip()
                if not cmd:
                    continue
                targets = [Path(os.path.expanduser(t.strip('\'"')))
                           for t in cmd.split() if t.strip('\'"').startswith(("/", "~/"))]
                if not targets:
                    w = shutil.which(cmd.split()[0])
                    if w:
                        targets = [Path(w)]
                for target in targets:
                    key_s = str(target)
                    if key_s in seen:
                        continue
                    seen.add(key_s)
                    _emit(target, "rx")


def run(k) -> list[dict]:
    out: list[dict] = []
    # Per-section wall time, carried to `tick_state` by the tick so `observe tick`
    # can name the slow checks. Each `_mark` closes the section since the last one.
    checks_ms: dict[str, float] = {}
    # `_monotonic`, not `time.monotonic`: tests patch `doctor.time` wholesale with
    # a namespace carrying only `time()` — the section clock must not die with it.
    _seg = [_monotonic()]

    def _mark(name: str) -> None:
        t = _monotonic()
        checks_ms[name] = checks_ms.get(name, 0.0) + (t - _seg[0]) * 1000.0
        _seg[0] = t
        # Flush on every mark, not just at the end: a check that raises
        # mid-run (a corrupt capability DB did exactly this live) must not
        # take the whole breakdown down with it -- the tick reads whatever
        # sections completed, which is the diagnostic the crash needs.
        k._doctor_check_ms = {n: round(v, 1) for n, v in checks_ms.items()}


    def add(severity: str, check: str, message: str, **extra) -> None:
        out.append({"severity": severity, "check": check, "message": message, **extra})

    w = k.wconn
    q = lambda sql, *a: w.execute(sql, a).fetchall()  # noqa: E731

    # A dream pass that died mid-run. It matters because the failure is SILENT in the worst way:
    # the row stays `running`, and `Dream.watermark()` used to read its watermark, so every pass
    # after it started after the gap and never saw those runs. The lease closes that (0011), and
    # this reports a pass whose lease has expired anyway -- a reclaimed row is history, but a
    # `running` row with no lease at all is a database that predates the migration or a caller
    # bypassing `Dream.run`.
    try:
        from holon.capabilities import dream as _dream
        stale = _dream.Dream(k.mconn, k.home).reclaim_stale()
        if stale:
            add("warning", "dream.stale",
                f"{len(stale)} dream pass(es) reclaimed: their lease expired, so they died rather "
                f"than finished ({', '.join(sorted(stale)[:4])})")
    except Exception as e:      # a capability that cannot be read must not silence the rest
        add("warning", "dream.stale", f"the dream lease could not be checked: {type(e).__name__}: {e}")

    # the dormant strategy seam (R-6, CONTRACT §9a): a present store must declare a version the
    # kernel knows; an absent one is fine (the bundle's joins fail open and log it)
    #
    # **AN ABSENT STORE IS REPORTED WHEN THE UNIT DECLARES ONE.** The loop used to `continue` on a
    # missing path, which made it a check that could never fire: both hard-coded paths stopped
    # resolving when the brick/store split moved them (measured 2026-11-15), and the check read the
    # same as a healthy corpus for as long as that was true. Resolution goes through `units.store`,
    # which derives the store from the manifest's own root, so a unit that moves is followed; a path
    # that is still missing is a finding rather than a silent skip.
    # **THE STORES THIS CHECK READS ARE THE KERNEL'S OWN PATH LAYER.** `paths.trajectory_db` and
    # `paths.logbook_db` are what `context.py` and the brief builder open, so a store the kernel cannot
    # read is exactly the one worth checking. Resolution used to go through `units.store` with a
    # per-slug branch for `logbook` -- the branch was standing in for a missing manifest declaration,
    # and the branch is what a third unit would have grown. The manifests now declare their stores
    # (`strategy` and `memory` gained a `store = "..."` line), so `units.store` answers for every unit
    # too; this check asks the path layer instead, because that is the copy every reader goes through.
    for name, path in (("trajectory.db", k.home.trajectory_db),
                       ("logbook.db", k.home.logbook_db)):
        # **ABSENCE IS NOT A FINDING; IT IS THE NORMAL STATE.** The comment above this loop says
        # "an absent one is fine (the bundle's joins fail open and log it)", and the code then
        # warned on exactly that -- so a HEALTHY instance collected two warnings and
        # `test_a_healthy_instance_is_clean_once_the_chair_key_exists` failed on the two rows it
        # exists to prove absent. Measured 2026-11-16: NOTHING in this distribution creates either
        # store. They are optional external stores written by the organism-side bricks (trajectory,
        # logbook), and `context.py` opens them behind `if not home.trajectory_db.exists()` and
        # answers empty -- which is the contract, not a degradation. The live instance does not
        # have them either, and it is healthy.
        #
        # The 2026-11-15 defect this loop was widened to catch was a store that DECLARED itself and
        # stopped resolving after the brick/store split -- a present store pointing nowhere. That is
        # a real finding, and it is still reported: by the resolver, through `cap integrity` and
        # `bylaws`, which is where a declared-but-unresolvable store is measured. This loop asks a
        # different question -- can the path layer read the store -- and its answer for an absent
        # store is "there is nothing to read", which is not a finding.
        if not path.exists():
            continue
        try:
            conn = connect(path, readonly=True)
            row = conn.execute("SELECT value FROM meta WHERE key='api_version'").fetchone()
            conn.close()
        except sqlite3.Error as e:
            add("warning", "extstore.version", f"{name} exists but does not declare an api_version ({e}); "
                "the bundle joins its schema blind (CONTRACT §9a)")
            continue
        if row is None or row[0] not in EXTERNAL_STORE_VERSIONS:
            v = row[0] if row else "none"
            add("warning", "extstore.version", f"{name} api_version {v!r} is not one this Holon knows "
                f"({', '.join(EXTERNAL_STORE_VERSIONS)}); the bundle may read it wrong")

    # THE PLUGIN SURFACE, BY NAME. A broken plugin used to hide behind a generic smoke failure;
    # `plugin.load` and `plugin.health` name it. Best-effort: a plugin capability that cannot be
    # read must not silence the rest of the doctor.
    try:
        from holon.capabilities import plugins as _plugins
        import holon
        _kernel_version = holon.__version__
        for _sev, _chk, _msg in _plugins.findings(k.home, _kernel_version):
            add(_sev, _chk, _msg)
    except Exception:
        pass

    _mark("prelude")
    parts = _isolation(k, add)
    _mark("isolation")
    _capability_reach(k, add, {})
    _mark("capability_reach")
    # The clock has a check; the WORK did not. See `_dispatch_liveness`: the AOS dispatched
    # nothing for an hour on 2026-11-12 with every other guard green, because the only file the
    # failures were written to had no consumer. The outcome is a row now, and this reads it.
    work = _dispatch_liveness(k, add)
    # ONE question, asked in one place: is the AOS WHOLE? The reboot inventory was sound and
    # the AOS did survive a reboot -- but nothing asked whether it came back whole.
    _aos_up(k, add, parts, work)
    _mark("liveness")
    # which checkout owns this instance (H-09's silent half): two checkouts sharing one
    # launcher made a stale checkout the live installation without a word
    recorded = None
    try:
        recorded = k.wconn.execute("SELECT value FROM settings WHERE key='code_root'").fetchone()
    except sqlite3.OperationalError:
        recorded = None
    if recorded:
        # the same root `holon init` records, decided by the same rule: counting parents differs
        # by one hop between `holon/cli.py` and this file, and two different roots meant every
        # healthy cold start warned about a stale checkout that did not exist.
        running = str(_distribution_root())
        if recorded[0] != running:
            add("warning", "code.root",
                f"this instance was last migrated from {recorded[0]}, but is running from {running} — "
                "one of them is stale (install.py --repoint, or merge that checkout)")
    _code_dirty(add)
    _db_lock_contention(k, add)
    _mark("code_db")
    _host(k, add)
    _mark("host")
    _lifecycle_coverage(k, add)
    _mark("lifecycle")
    _smoke_findings(k, add)
    _mark("smoke")
    _notion_mirror(k, add)
    _telegram_surface(k, add)
    _mark("surfaces")
    _approve_age(k, add)
    _schema_behind(k, add)
    _approval_starvation(k, add)
    _mark("approvals")
    # The cost sensor has no sample. A bound on a number nothing measures is a bound that cannot
    # fire, and the metric that scores the whole token-less discipline read 0.0 on the live
    # instance because no run carried a cost: 0 of 530. So the Chair is told which departments are
    # blind, rather than reading "0.0" as "free". A department whose runs are PARTLY priced is not
    # named: it has a sample, and the number is merely incomplete.
    cost_window = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    for r in q("SELECT t.dept_id, d.slug, count(*) AS n FROM runs r JOIN tasks t ON t.id=r.task_id "
               "LEFT JOIN departments d ON d.id=t.dept_id "
               "WHERE r.started_at>? AND r.cost IS NULL GROUP BY t.dept_id", cost_window):
        total = q("SELECT count(*) FROM runs r JOIN tasks t ON t.id=r.task_id "
                  "WHERE r.started_at>? AND t.dept_id=?", cost_window, r["dept_id"])[0]["count(*)"]
        if total and total == r["n"]:
            add("warning", "metrics.unpriced",
                f"dept:{r['slug'] or r['dept_id']} has {r['n']} run(s) and not one carries a cost: "
                "cost_per_verified_result has no sample, so its bound cannot fire (the harness "
                "reports usage, or the driver does not: see `holon metrics --dept <slug>`)")

    _mark("metrics")
    # K-2: a closed incident with neither a registered guard nor a waiver
    #
    # A STRUCTURAL incident raises no guard finding, and that is not a weakening: an incident
    # whose subject is the loop itself -- "runs keep failing on tsk_…", "doctor reports aos.up",
    # "the feedback loop failed", "schedule sch_… keeps failing" -- has NO FIX to guard, because
    # the loop is the guard. Measured on the live instance 2026-11-24 by the mechanism that
    # OPENED each closed incident: runs keep failing/dying 2,962, doctor reports 285, other
    # mechanisms 38, schedule-keeps-failing 47 -- and 0 that were a person or agent's own work.
    # So the check fired on ~3,332 rows that can never satisfy it, and the report carried 1,304
    # of them every heartbeat: noise that trains the reader to skip the check.
    #
    # What STILL raises is where a fix was named: an invariant violation, a rubric that stopped
    # parsing, a script work that breached its approval, and -- the case the check exists for --
    # a work-class incident, where a missing guard means the regression comes back silently.
    _structural_titles = ("runs keep failing", "runs keep dying", "doctor reports",
                          "housekeeping step failed", "loop failed", "scheduled backup failed",
                          "keeps failing")

    def _is_structural_incident(title: str) -> bool:
        low = title.lower()
        return any(p in low for p in _structural_titles)

    _closed = q("SELECT id, title FROM tasks WHERE status='done' AND task_class='incident' AND stage IS NULL")
    _scoped = 0
    for t in _closed:
        if _is_structural_incident(t["title"]):
            # Counted, not listed: one line per scoped incident is the same 3,332-row flood this
            # change removes, merely relabelled. The count is the audit trail.
            _scoped += 1
            continue
        if q("SELECT 1 FROM guards WHERE work_id=?", t["id"]):
            continue
        if k._setting(f"incident:{t['id']}:waived"):
            continue
        add("warning", "incident.guard",
                f"{t['title']}: closed without a guard or a waiver — the fix leaves nothing that "
                f"re-checks it (a `guard` field on the fix's result, or "
                f"`holon incident waive {t['id']}`)")
    if _scoped:
        add("info", "incident.structural",
            f"{_scoped} closed incident(s) scoped out of incident.guard: the mechanism that opened "
            f"them is its own guard (runs keep failing/dying, doctor reports, a failing schedule), "
            f"so no re-check is owed. Counted rather than listed, because listing them is the flood "
            f"this change removes")

    _mark("incident_guard")
    # U4 (bound invariants, 2026-11-14): the K-2 guard mechanism is the one surface that runs a
    # Chair-authored check on every heartbeat, and it is fed by [checks.class] entries. An empty
    # registry with no classes means the mechanism is switched off: no incident fix leaves a guard,
    # and no invariant is enforced between releases. The corpus can be rich (89 design records,
    # 373 ledger rows) while the runtime enforces nothing the Chair wrote.
    classes = (k.config.get("checks") or {}).get("class") or {}
    try:
        guards = k.wconn.execute("SELECT count(*) FROM guards").fetchone()[0]
    except Exception:
        guards = 0
    if not classes and not guards:
        add("warning", "guards.empty",
                "no [checks.class] entry and no registered guard: the heartbeat runs no Chair-authored "
                "check, so every invariant is enforced only when a person or an agent remembers to look")
    # U4: a bound record with no binding and no waiver is a decision nothing enforces. The corpus
    # is docs/decisions/AD-*.md (front matter: status, binding, subject, waiver); a record that
    # cannot be checked must say so in `waiver`, or the corpus grows a silent tail.
    import re as _re
    # **THE CORPUS IS THE DISTRIBUTION'S, NOT THE INSTANCE'S.** This globbed
    # `k.home.root/"docs"/"decisions"`, and no instance has a `docs/` at all: the live home
    # carries none, and nothing in `holon/` or `install.py` creates one. So the glob was empty
    # on every real machine and the check could not fire -- measured 2026-11-16, instance count
    # 0 against a distribution holding 5 AD records, and `ad.unbound` findings `[]`. A Chair who
    # added an active record with neither `binding` nor `waiver` got no finding, which is the
    # exact silent tail the rule exists to prevent. The corpus root is the one `ad.py` already
    # reads through `_dist()`, so both sides agree about where the records live.
    from holon.integrity.lint import DIST as _DIST
    from holon.integrity.lint import binding_resolves as _lint_binding_resolves
    decisions = _DIST / "docs" / "decisions"
    for f in sorted(decisions.glob("AD-*.md")) if decisions.is_dir() else []:
        head = f.read_text(errors="replace")[:2000]
        if not head.startswith("---"):
            continue
        fm = head.split("---", 2)[1]
        def _key(name):
            m = _re.search(rf"^{name}:\s*(.*)$", fm, _re.M)
            return (m.group(1).strip().strip('"').strip("'") if m else "")
        if _key("status") != "active":
            continue
        _binding = _key("binding")
        if not _binding and not _key("waiver"):
            # `add` takes (severity, check, message) -- there is no `where` parameter, so the
            # record's name goes IN the message, as every other call site here does. This line
            # passed `f.name` as a fourth argument, which raised TypeError the moment the glob
            # matched anything: the rule was doubly dead. Wrong root, and a crash waiting behind
            # it for the first machine that did have an instance-side corpus.
            add("error", "ad.unbound",
                f"{f.name} is active with no `binding` and no `waiver`: nothing enforces it. Bind it "
                f"to a [checks.class] entry (or a test) or record why it cannot be checked")
        elif _binding and not _lint_binding_resolves(
                _binding, (k.config.get("checks") or {}).get("class") or {}):
            # A BINDING THAT NAMES NOTHING IS THE SAME SILENCE WITH A BETTER FONT. The rule above
            # only asked whether the field was non-empty, so `binding: "some-future-check"` read as
            # enforced forever -- which is the exact failure the AD-007 comment warns about ("a
            # binding the instance does not run reads as 'this law is enforced' when it is not").
            # A binding resolves when it names a `[checks.class]` entry the instance runs, or a
            # test file that exists in this distribution.
            add("error", "ad.unbound",
                f"{f.name} names binding `{_binding}`, which is not a [checks.class] entry this "
                f"instance runs and not a test file in this distribution: the record reads as "
                f"enforced and is not. Fix the binding or record a `waiver`")

    _mark("bindings")
    # H-14: collection is the Chair's manual act — say so when configured retention is overdue
    r = k.config.get("retention", {})
    windows = [int(r.get(k, 0)) for k in ("runs_days", "messages_days")]
    if any(w > 0 for w in windows):
        # NO LOCAL IMPORT. The module already imports these at the top; a local
        # `from datetime import datetime` makes `datetime` a LOCAL name for the whole
        # function, so every later use of it in `run()` raises `UnboundLocalError` -- and
        # the local import is inside a branch, so the failure lands wherever the branch is
        # NOT taken. (It did: the backup's age check, further down, died on it.)
        window = min(w for w in windows if w > 0)
        last = k._setting("gc:last_run")
        if not last or last < (datetime.now(timezone.utc) - timedelta(days=window)).strftime("%Y-%m-%dT%H:%M:%S.%fZ"):
            add("warning", "retention.overdue",
                f"no `holon gc --apply --force` in over {window} days (last: {last or 'never'}) — run directories and "
                "messages past [retention] sit uncollected; dry-run `holon gc` first, back up, then apply")

    _mark("retention")
    # U1/U3: the bylaws's synced view must not be older than its source, nor the registry than the sync
    from holon.bylaws import units as units_mod
    manifests, _ = units_mod.load(k.home)
    # A manifest outside the manifest directory is invisible to load() and to lint: the next
    # `bylaws sync` would empty the capability layer with no error. Name it before it happens.
    for orphan in units_mod.orphan_manifests(k.home):
        add("error", "bylaws.orphan",
            f"{orphan}: a unit manifest outside {k.home.bylaws_units_dir.name}/ — the kernel cannot see "
            f"it, and `holon bylaws sync` would empty the units tables; move it into "
            f"{k.home.bylaws_units_dir}/")
    if manifests:
        newest = max(u["mtime"] for u in manifests.values())
        row = w.execute("SELECT max(synced_at) FROM units").fetchone()
        if not row[0] or row[0] < newest:
            add("warning", "bylaws.stale",
                f"a unit manifest changed after the last `holon bylaws sync` ({newest[:19]}): the tables, "
                "pooled reach and registry are a stale view of the bylaws")
        reg = k.home.bylaws_registry
        if row[0] and reg.exists():
            # no local import: a local `from datetime import datetime` makes `datetime` a
            # local name for the WHOLE function (see the retention check above)
            reg_at = datetime.fromtimestamp(reg.stat().st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            if reg_at < row[0]:
                add("warning", "bylaws.registry",
                    "bylaws/registry.md is older than the last sync: `holon bylaws emit` regenerates it")

    # C3: a unit whose health probe fails is down for everyone who pools it — name the
    # departments, so a planner routes around the dead tier before spending anything.
    #
    # The convention is that a unit's health runs as a smoke check named "<unit>:<service>".
    # That name is WRITTEN by `execution/service.smoke_checks` from the manifest's own `health`
    # field (added 2026-10-24 by the plan's red-team, attack 5); before it, this check and
    # `capabilities/context`'s `(down)` marker both read that name and nothing emitted it, so
    # a unit declaring `health = "…"` reported nothing and no duty ever ran the probe.
    #
    # Every category, not only surfaces: the check is about a declared health probe failing,
    # which is category-independent. It was gated on `category == "surface"` until 2026-10-24,
    # which left every `service`-category unit — a whole pooled foundation — invisible to the only
    # mechanism that reports a dead capability. Measured then with a control clone that differed
    # only in that field: the surface clone warned, the `service` original said nothing, same
    # exit-127 command. A surface keeps its historical `surface.down` key (operator tooling
    # matches it); every other category reports `unit.down`.
    try:
        failed = {r["name"]: r for r in k.smoke_results()
                      # A RETIRED CHECK IS NOT A DEAD UNIT. `run_smoke` marks one `ok=None,
                      # retired=True` (shape: `exit_code=None, seconds=0.0`), and `not r["ok"]` read
                      # that as a failing check -- so this unit-health sweep called a HEALTHY unit
                      # dead and opened an incident for it. The fifth consumer of the shape:
                      # `cli.py` (`4904c03`), the smoke arm (`873d5af`), the claim gate and the
                      # capability posture -- the census found these two and now guards for more.
                      if r.get("ok") is False and not r.get("retired")}
    except RuntimeError as e:   # the same dead-runner guard as the smoke loop: one finding, not a crash
        add("warning", "smoke.unreachable",
            f"the unit health probes could not run — the isolated runner does not answer ({e})")
        failed = {}
    for slug, u in units_mod.load(k.home)[0].items():
        for s in u["services"]:
            r = failed.get(f"{slug}:{s['id']}")
            if r:
                who = "every department" if "*" in u["pool_of"] else ", ".join(u["pool_of"] or ["nobody"])
                check = "surface.down" if u["category"] == "surface" else "unit.down"
                add("warning", check,
                    f"{slug}:{s['id']}: its health probe failed (exit {r['exit_code']}) — pooled by: {who}"
                    " — briefs mark the route (down); route around it")

    _mark("units")
    # databases
    for name, conn in (("work.db", k.wconn), ("memory.db", k.mconn)):
        r = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if r != "ok":
            add("error", "db.integrity", f"{name}: {r}")
        for row in conn.execute("PRAGMA foreign_key_check").fetchall()[:20]:
            add("error", "db.foreign_keys", f"{name}: {tuple(row)}")

    # ── memory.db, STRUCTURAL only ────────────────────────────────────────────────────────────
    # G7's split: a structural check belongs here because it can only be one answer ("the FTS index
    # is out of step with the table" is true or false), while a statistical one moves as the corpus
    # grows and would make a healthy instance read red. The statistical measures live in
    # `holon/integrity/metrics.py` and are reported by `holon metrics`, which never changes an exit
    # code. Measured while writing this: the distribution had NO memory checks at all, so a store
    # whose index had drifted read the same as an intact one.
    if k.mconn is not None:
        _memory_structural(k, add)

    # graph invariants
    for r in q("SELECT t.id FROM tasks t WHERE t.status='claimed' AND (SELECT count(*) FROM runs r "
               "WHERE r.task_id=t.id AND r.status='running') <> 1"):
        add("error", "graph.claimed_run", f"{r[0]} is claimed but does not have exactly one running run")
    for r in q("SELECT r.id, t.id, t.status FROM runs r JOIN tasks t ON t.id=r.task_id "
               "WHERE r.status='running' AND t.status<>'claimed'"):
        add("error", "graph.claimed_run", f"run {r[0]} is running but its stage {r[1]} is {r[2]}")
    for r in q("SELECT s.id FROM tasks s LEFT JOIN tasks w ON w.id=s.parent_id "
               "WHERE s.stage IS NOT NULL AND (w.id IS NULL OR w.stage IS NOT NULL)"):
        add("error", "graph.stage_parent", f"stage {r[0]} is not inside a work node")
    for r in q("SELECT w.id, w.title FROM tasks w WHERE w.stage IS NULL AND w.status='open' AND NOT EXISTS "
               "(SELECT 1 FROM tasks s WHERE s.parent_id=w.id AND s.status IN ('ready','claimed'))"):
        add("error", "graph.stuck", f"open work {r[0]} ({r[1]}) has no ready or claimed stage")
    for r in q("SELECT w.id FROM tasks w WHERE w.stage IS NULL AND w.status='waiting' AND NOT EXISTS "
               "(SELECT 1 FROM tasks c WHERE c.parent_id=w.id AND c.stage IS NULL)"):
        add("error", "graph.stuck", f"work {r[0]} waits on sub-tasks but has none")
    for r in q("SELECT w.id FROM tasks w WHERE w.status='blocked' AND NOT EXISTS (SELECT 1 FROM task_needs n "
               "JOIN tasks d ON d.id=n.needs_id WHERE n.task_id=w.id AND d.status<>'done')"):
        add("error", "graph.stuck", f"work {r[0]} is blocked though everything it needs is done")
    # The SAME liveness rule the claim query uses (work.py): a stage is dead only if it CANNOT be
    # claimed. A retro on a `done` or `failed` work is the review of that work and is claimable by
    # design -- `_finish` preserves it on purpose -- so this check called the loop's own terminal step
    # dead and reported it as an error. Measured 2026-11-15: 52 such stages, every one a false error,
    # because the two halves of the kernel disagreed about whether a retro can outlive its work.
    # `cancelled` is still dead: the Chair stopped that work and there is no result to review.
    for r in q("SELECT s.id, s.stage, w.status FROM tasks s JOIN tasks w ON w.id=s.parent_id "
               "WHERE s.stage IS NOT NULL AND s.status IN ('ready','claimed') AND w.status IN "
               "('done','failed','cancelled') AND NOT (s.stage = 'retro' AND w.status <> 'cancelled')"):
        add("error", "graph.stage_dead", f"stage {r[0]} ({r[1]}) is {r[2]} and still waits for a body: "
                                         f"its work is closed, so nothing it produces lands anywhere")
    for r in q("SELECT a.id, a.approver FROM tasks a WHERE a.stage='approve' AND a.status IN ('ready','claimed') "
               "AND a.approver LIKE 'emp:%' AND NOT EXISTS (SELECT 1 FROM employees e WHERE 'emp:' || e.id = "
               "a.approver AND e.status IN ('active','probation'))"):
        add("error", "graph.approver", f"approval {r[0]} waits on {r[1]}, who is not active")
    # An approval nobody picks up is invisible to every other check: the work behind it is stalled,
    # the requester waits, and the only signal is a number in `holon status`. Measured 2026-11-14: one
    # approval ready for 5.5 hours. Six hours is the line: past it the approver has had a working day.
    stale_after = int((k.config.get("healing") or {}).get("approval_stale_hours", 6))
    for r in q("SELECT a.id, a.approver, a.created_at FROM tasks a WHERE a.stage='approve' "
               # THE CUTOFF CARRIES THE WRITER'S MASK. `datetime('now', ?)` returns a
            # space-separated timestamp while the kernel writes 'YYYY-MM-DDTHH:MM:SS.ffffffZ', and
            # a cross-format string comparison never matches -- measured 0 rows against a row
            # older than the threshold -- so this check was structurally unable to fire on the
            # very population it exists to report.
            "AND a.status='ready' AND a.created_at < strftime('%Y-%m-%dT%H:%M:%SZ','now', ?)",
               f"-{stale_after} hours"):
        add("warning", "graph.approval_stale",
            f"approval {r[0]} has waited {stale_after}+h for {r[1] or 'an approver'}: a stalled work the "
            f"requester cannot see (holon task show {r[0]})")
    # a ready stage nobody can claim waits forever: its assignee is out, or no one in reach performs it
    staff: dict[str | None, set[str]] = {}
    # an employee's record may narrow them to task classes (the class gate in the claim query):
    # such an employee may pick up only work whose class is one of theirs. An employee whose
    # record names no class is not narrowed, and may pick up anything.
    narrowed: dict[str, set[str]] = {}
    # per employee: their department, and the stages their roles perform
    emp: dict[str, tuple[str | None, set[str]]] = {}
    for e in q("SELECT id, dept_id, roles, task_classes FROM employees WHERE status IN ('active','probation')"):
        stages = {s for role in json.loads(e[2] or "[]") for s in vocab.ROLE_STAGES[role]}
        staff.setdefault(e[1], set()).update(stages)
        emp[e[0]] = (e[1], stages)
        classes = json.loads(e[3] or "[]")
        if classes:
            narrowed[e[0]] = set(classes)
    working = {r[0] for r in q("SELECT id FROM employees WHERE status IN ('active','probation')")}
    exec_dept = (q("SELECT id FROM departments WHERE slug=?", vocab.EXECUTIVE) or [[None]])[0][0]
    for r in q("SELECT id, stage, dept_id, assignee, task_class, lane FROM tasks WHERE status='ready' "
               "AND stage IS NOT NULL AND stage<>'approve'"):
        if r[3]:
            if r[3] not in working:
                add("error", "graph.unstaffed", f"{r[1]} stage {r[0]} is assigned to {r[3]}, who is not active")
            continue
        if r[5] == "script" and r[1] == "execute":
            # the KERNEL runs a script lane's execute: no employee performs it, and none needs to.
            # The repo already exempts the script lane elsewhere (schedules.py, the run check
            # below), so this one check reported a healthy script work as unstaffed — and an
            # unstaffed error is an INCIDENT, which is work with a body behind it, raised for work
            # that needs no body at all.
            continue
        reach = staff.get(r[2], set()) | (staff.get(exec_dept, set()) if r[2] is None or r[1] == "verify" else set())
        if r[1] not in reach:
            # NAME THE BODY WHO COULD DO IT, IF THERE IS ONE. "No active employee who can claim it
            # performs 'plan'" sends the reader to LOOK FOR a planner, and on the live estate the
            # planner exists and is `paused` -- so the sentence is true and useless. MEASURED
            # 2026-11-24: 22 of 23 unstaffed rows were one department's plans, unclaimable because
            # of a SINGLE paused planner (`Remy`, paused by the Chair's own ruling), and the message
            # said nothing that distinguished "no such role exists" from "the role exists and is
            # stood down". That is the round-146 shape -- a cause withheld -- and the pair is the
            # round-74 shape too (a `paused` employee is not `active`, and the reader cannot see
            # that from the count).
            _held_by = [e for e in q("SELECT id, name, dept_id, status, roles FROM employees")
                        if r[1] in {s2 for role in json.loads(e[4] or "[]")
                                    for s2 in vocab.ROLE_STAGES[role]}
                        and e[3] != "active"
                        and (e[2] == r[2] or r[2] is None)]
            _who = (f"; {', '.join(f'{e['name']} is {e['status']}' for e in _held_by)} could perform it"
                    if _held_by else
                    (f"; nobody in this department performs '{r[1]}', which is a roster gap rather than a "
                     "stood-down body" if not q("SELECT 1 FROM employees WHERE dept_id=? AND "
                                                "status IN ('active','probation')", r[2]) else ""))
            add("error", "graph.unstaffed",
                f"{r[1]} stage {r[0]}: no active employee who can claim it performs '{r[1]}'{_who}")
            continue
        if r[4]:
            # the class gate: an employee narrowed to classes may pick up only work whose class is
            # one of theirs. The stage can never be claimed when every employee who could reach it
            # is narrowed away from this class. An employee whose record names no class is not
            # narrowed, so one of them in reach keeps the stage claimable.
            candidates = {e for e, (dept, stages) in emp.items()
                          if r[1] in stages and (dept == r[2] or (dept == exec_dept and (r[2] is None or r[1] == "verify")))}
            if candidates and not any(r[4] in narrowed.get(e, set()) or e not in narrowed
                                      for e in candidates):
                add("error", "classes.unstaffed",
                    f"{r[1]} stage {r[0]}: its task class {r[4]!r} is held by no active employee in reach — "
                    "no one may claim it (give an employee that class, or change the work's class)")

    _mark("graph")
    # WHEN NO EMPLOYEE CAN REACH THE GRADE, EVERY SUCH PLAN ESCALATES TO THE CHAIR -- AND THE QUEUE
    # THAT PRODUCES IS INVISIBLE AS A CAUSE. Measured live 2026-11-23: 158 approve stages ready and
    # routed to the Chair, against 235 approvals employees have actually completed. The grade reasons
    # on a sample read:
    #
    #   "a script work runs unattended, with no body to check it: floor G2"
    #   "task class 'improvement' has fewer than 3 verified successes (novel work): floor G2"
    #
    # and every employee holds **G1**. So the two structural floors sit one above every employee's
    # ceiling, and the whole script-lane and novel-work estate can only be signed off by the Chair.
    # Both mechanisms are correct on their own; the disagreement between them is the defect, and it
    # announces itself only as a queue that never drains. Round 82 found the CEO's card said G4 and
    # the table said G1 -- this is the same table, read against the grading instead of a card.
    #
    # Reported as a finding with counts, not fixed: widening an employee's authority is the Chair's
    # (set_authority's own contract), and so is changing the floors. What the kernel can do is stop
    # the cause from being silent.
    try:
        # THE CEILING IS ONE RULE, SHARED with `Work.propose`'s mint-time warning (G1(b)). This
        # loop recomputed it here; two computations of one number is how a warning and a finding come
        # to describe different worlds. It still names the person holding it -- the finding's whole
        # value is that it says WHO -- but the number comes from `org.max_employee_grade()`.
        # THE CEILING IS COMPARED LIKE FOR LIKE, THE RULE `resolve_approver` USES. This read
        # `max(max_employee_grade(c) for c in every class)` -- a class-BLIND estate number -- and
        # the deciding row was the `*` G3 that `repair` re-imports through the `*` fallback, so the
        # comparison was against a number nobody holds for the class the work is actually in.
        # MEASURED LIVE 2026-11-25: 113 grade-3 `improvement` approvals sat above that class's G2
        # ceiling while the check, comparing against 3, stayed silent; the class that mattered was
        # never in the query. The comment that declared the estate-wide max deliberate is the
        # defect written down as an intention, and it is rewritten with this fix.
        _wait = {}
        for _t in q("SELECT coalesce(task_class, '*') AS tc, grade, count(*) FROM tasks "
                    "WHERE stage='approve' AND status='ready' AND approver=? "
                    "GROUP BY tc, grade", vocab.CHAIR):
            _cls = None if _t[0] == "*" else _t[0]
            _ceil = k.org.max_employee_grade(_cls)
            if _t[1] is not None and _t[1] > _ceil:
                _wait[(_t[0], _t[1])] = (_t[2], _ceil)
        _stuck = {g: v for g, v in _wait.items()}
        if _stuck:
            _n = sum(v[0] for v in _stuck.values())
            _grades = ", ".join(
                f"{cls} G{g}: {v[0]} (ceiling G{v[1]})" for (cls, g), v in sorted(_stuck.items()))
            add("error", "approvals.unreachable",
                f"{_n} ready approval(s) sit at a grade no employee can sign for their task class "
                f"({_grades}), so every one routes to the Chair. The ceiling is per class because "
                f"that is what `authority_of` reads: a class row shadows the wildcard, and a class "
                f"row below the wildcard is invisible until something counts the queue. The grading "
                f"floors that produce these grades -- script-lane work and novel task classes among "
                f"them -- sit above the class ceiling. Either widen the class row "
                f"(`holon charter authority --set-for <emp> --task-class <class> --max-grade G<n> "
                f"--reason '<why>'`) or lower the floors; both are the Chair's, and this is the "
                f"measurement that makes the choice visible")
            parts["approvals"] = parts.get("approvals", 0) + 1
    except Exception as e:                                    # pragma: no cover - defensive
        add("error", "approvals.unreadable", f"approval reach could not be read: {e}")

    # A CLASS ROW THAT SHADOWS A HIGHER WILDCARD. `authority_of` prefers the class-specific row and
    # falls back to `*`, which is right -- a class row is the more specific statement. But an EARNED
    # DEMOTION writes the class row and leaves the wildcard alone, so an employee can read as G2
    # everywhere and be refused G2 on the one class that matters. Nothing reports it, so the queue
    # that results looks stuck while the rule is working exactly as written.
    #
    # MEASURED LIVE 2026-11-25: six rows across five people, and 371 ready approvals of which 0 would
    # move under a re-derivation -- every one of them at the Chair because a class row said so.
    # This is not a defect and must not be reported as one: it is the precedence rule, made visible.
    try:
        _shadow = q("SELECT c.approver, c.task_class, c.max_grade, "
                    "COALESCE((SELECT max_grade FROM authority w WHERE w.approver=c.approver "
                    "AND w.task_class='*'), -1) AS wildcard "
                    "FROM authority c WHERE c.task_class!='*' AND c.max_grade < COALESCE("
                    "  (SELECT max_grade FROM authority w WHERE w.approver=c.approver "
                    "  AND w.task_class='*'), -1) ORDER BY c.approver, c.task_class")
        if _shadow:
            _names = {}
            for _r in q("SELECT id, name FROM employees WHERE status IN ('active','probation')"):
                _names["emp:" + _r[0]] = _r[1]
            _rows = ", ".join(
                f"{_names.get(r['approver'], r['approver'])} {r['task_class']} G{r['max_grade']} "
                f"(wildcard G{r['wildcard']})" for r in _shadow)
            add("warning", "authority.shadowed",
                f"{len(_shadow)} class row(s) sit BELOW the same person's wildcard, so the class wins "
                f"and the wildcard never applies: {_rows}. A class row is the more specific statement "
                f"and `authority_of` is right to prefer it -- but an earned demotion writes only the "
                f"class row, so the person reads as G{{wildcard}} everywhere and is refused it on this "
                f"class. Approvals they would have signed route to the Chair instead, and the queue "
                f"looks stuck while the rule is working. Widen the class row "
                f"(`holon hr authority <emp> <grade> --class <class> --reason <why> --force`) if that "
                f"is the intent; "
                f"otherwise this is the measurement that explains the queue")
            parts["authority"] = parts.get("authority", 0) + 1
    except Exception as e:                                    # pragma: no cover - defensive
        add("error", "authority.unreadable", f"authority rows could not be read: {e}")

    # A GATE NOTHING CAN RELEASE. `[breaker] class_checks` is the binding that lets a named check
    # clear a gate (BYLAWS §6), and it is UNSET here -- so every gate opens with `check_id` NULL,
    # `enter_probing` refuses a blank one, and `holon lifecycle release` is the only exit. There is
    # a second lock on the same row: a gate a RUN failure opens has no guards row to run its bound
    # check from, because `_register_guard` writes only from an incident's VERIFIED execute output
    # carrying a `guard` field -- measured 2026-11-23, **0 guards registered, 0 incident works with a
    # verified execute output**. So no gate has a repair, no gate has a check, and the Chair's release
    # is the only way out of all of them at once.
    #
    # THE THIRD LOCK IS FIXED (2026-11-24, `6d9ab29`): `_class_check_triggers` now runs each
    # `[breaker] class_checks` check on the heartbeat and re-arms every gate bound to it, with no
    # guards row required -- because the binding IS the statement that this check is the repair for
    # this class. This message used to name `_guard_triggers` as the one re-arm path and describe the
    # empty `guards` table as a second lock; both are now wrong, and a message that still reads that
    # way sends the Chair to bind a class when the binding is already in place and the gates simply
    # PREDATE it. A gate carries the check name only at the moment it opens, so an existing row keeps
    # a NULL `check_id` and only `holon lifecycle release` clears it.
    #
    # Reported here because no surface carries it. BYLAWS §6 states the consequence in one sentence;
    # no command surface mentions `class_checks`, `doctor` never did before this row, and the gate
    # surface itself is honest per-row (`re-arms when: the Chair releases it`). The ESTATE-WIDE cause
    # was invisible, so 34 growing gates read as 34 separate Chair decisions rather than one missing
    # binding. Measured live the same day: 5 gates at 02:00, 13 by 14:00, 34 by 20:00, and 48 total.
    try:
        # ONLY ROWS THAT ARE ACTUALLY GATES. `automation_gates` holds two kinds of row: a GATE
        # (`state='gated'`, or `'probing'` for one whose probe has not resolved) and a STREAK
        # (`state='retrying'` -- failures recorded, not yet at the gate threshold). `is_gated` is
        # true only for the first kind, and `release` accepts only `gated` and `probing`. Reading
        # every row therefore counted 7 streak rows as gates and told the Chair that
        # `holon lifecycle release` would clear them -- a command that answers "is not gated at
        # plan; nothing to release" for exactly those rows. MEASURED 2026-11-24: 64 rows reported,
        # 57 of them gates, and release refused the other 7 by design.
        _rows = q("SELECT subject_key, stage, mode, check_id, state, auto_probes "
                  "FROM automation_gates")
        _gated = [g for g in _rows if (g[4] or "") in ("gated", "probing")]
        _streaks = len(_rows) - len(_gated)
        _bound = int((k.config.get("breaker", {}) or {}).get("class_checks", {}) and
                      len(k.config["breaker"]["class_checks"]) or 0)
        _nocheck = [g for g in _gated if not (g[3] or "").strip()]
        _guards = q("SELECT count(*) FROM guards")
        if _nocheck:
            _keys = ", ".join(sorted({f"{g[0].split(':')[0]}:" for g in _nocheck}))
            _modes = ", ".join(sorted({str(g[2] or "?") for g in _nocheck}))
            # A gate with no bound check is not fully unreleasable any more: since 2026-12-08 the
            # heartbeat's `auto_probe_unbound` sweep grants each one a bounded budget of automatic
            # probes (`[breaker] unbound_probe_{after_s,max,batch}`), because the probe IS the test
            # for a transient fault. What remains true -- and what this check still names -- is that
            # such a gate cannot re-arm on a VERIFIED repair: it has no check to pass. A subject
            # that spends its whole auto-probe budget stays gated, and `holon lifecycle release` or
            # a `class_checks` binding is still the way out. The count below is the UNBOUND
            # population, auto-probe budget or not: it is the population with no repair statement.
            _maxp = int((k.config.get("breaker") or {}).get("unbound_probe_max", 3) or 0)
            _spent = sum(1 for g in _nocheck
                         if _maxp <= 0 or int(g[5] or 0) >= _maxp) if len(_nocheck[0]) > 5 else 0
            add("error", "breaker.unreleasable",
                f"{len(_nocheck)} automation gate(s) have no bound check, so none can re-arm "
                f"on a verified repair: `[breaker] class_checks` is {_bound and f'set for {_bound} class(es)' or 'UNSET'} "
                f"and no gate carries a `check_id` (subjects {_keys}; modes {_modes}). "
                + (f"{_spent} of them have spent their auto-probe budget "
                   f"(`[breaker] unbound_probe_max={_maxp}`); the rest are probing automatically. "
                   if _maxp > 0 else "")
                + f"The exits are `holon lifecycle release`, a `class_checks` binding, or the "
                f"bounded auto-probe sweep. A gate carries the check name only at the moment it "
                f"opens, so rows that PREDATE a binding keep a NULL `check_id` -- the binding fixes "
                f"future gates, not the ones already open. Check first whether the class is bound "
                f"({_bound and 'yes' or 'no'}); if it is, these {len(_nocheck)} predate it and need "
                f"`holon lifecycle release` or the auto-probe budget, not another binding. "
                f"Otherwise bind the class (BYLAWS §6) and the next failure will carry it."
                + (f" ({_streaks} further row(s) are `retrying` streaks, not gates -- they hold "
                   f"nothing and release refuses them by design, so they are not counted here.)"
                   if _streaks else ""))
            parts["breaker"] = parts.get("breaker", 0) + 1
    except Exception as e:                                    # pragma: no cover - defensive
        add("error", "breaker.unreadable", f"automation gates could not be read: {e}")

    # THE STAGE COLUMN IS WRITTEN AND NOT ENFORCED. `automation_gates` is keyed
    # `(subject_key, stage)` on write -- `record_failure` writes one row per pair, `record_success`
    # and `enter_probing` both take the stage, and the gate surface prints it as the thing a Chair
    # releases. But `gated_task_ids` -- the one reader that ENFORCES it, on every claim -- matches the
    # subject alone and ignores the stage, so a gate written at one stage holds every ready stage of
    # that subject.
    #
    # MEASURED LIVE 2026-11-23, and the number MOVED WHILE I MEASURED IT. A mid-round snapshot read
    # 243 ready tasks held, of which 175 sat at a stage the gate did not name (112 `approve`, 57
    # `plan`, held by a gate recorded at `research`). The same query twenty minutes later read 76
    # held, 4 of them mismatched (4 `retro` held by a gate at `execute`). So the population drains on
    # its own -- `record_success`, the orphan sweep and the Chair's releases -- and a headline taken
    # once is a value of a moment, not a state. Check #2 above and this one read the CURRENT figure;
    # the 175 is history. The r113 lesson, re-earned: a spot-check that agrees is not a population
    # check, and a population changes while it is being counted.
    #
    # What did NOT move is the shape: 29 of the held stages had been created 2026-11-15 and never
    # ran, while `dispatch.dead` -- which reads only the `dispatches` table -- reported 0, because the
    # recurring firing writes no dispatch row. The same invisible death from the other side.
    #
    # Reported, not changed: round 32 removed `g.stage = t.stage` deliberately (a gate on `execute`
    # left plan and verify claimable, so two-thirds of a stopped subject ran), and removing the stage
    # check was the right answer to that question. What it did not answer is the inverse -- which
    # stages a gate SHOULD hold -- and that is a policy call, not a bug fix. The measurement makes
    # the cost of the present choice visible either way.
    try:
        # THE SAME SUBJECT RULE `gated_task_ids` USES, COPIED BECAUSE IT IS NOT IMPORTABLE HERE
        # WITHOUT A CYCLE: a work is held under `work:<id>`, or under `template:<id>` when its
        # parent was created by `_fire_recurring`. A schedule arm reaches a task through
        # `dispatches` -> `runs` -> the run's task, which is why a recurring firing with no dispatch
        # row is invisible to it.
        _held = q(
            "SELECT t.id, t.stage, g.stage AS gate_stage FROM tasks t "
            "JOIN tasks w ON w.id=t.parent_id "
            "JOIN automation_gates g ON g.state='gated' AND g.subject_key IN ("
            "  (CASE WHEN w.requested_by LIKE 'recurring:%' "
            "   THEN 'template:' || substr(w.requested_by, 11) "
            "   ELSE 'work:' || w.id END), 'work:' || w.id) "
            "WHERE t.status='ready'")
        _hold = 0
        _by_stage = {}
        for _tid, _ts, _gs in _held:
            if _ts and _ts != _gs:
                _hold += 1
                _by_stage[_ts] = _by_stage.get(_ts, 0) + 1
        if _hold:
            _shape = ", ".join(f"{n}x {st}" for st, n in sorted(_by_stage.items(), key=lambda kv: -kv[1])[:5])
            add("warning", "breaker.stage_scope",
                f"{_hold} ready task(s) are held by a gate recorded at a DIFFERENT stage "
                f"({_shape}): `automation_gates` is keyed (subject, stage) on write and enforced on "
                f"the subject alone, so one failure stops work at stages it never named. Round 32 "
                f"removed the stage check deliberately -- a gate on `execute` then left plan and "
                f"verify claimable -- so the inverse question (which stages a gate SHOULD hold) is a "
                f"policy call, and this is its measured cost")
    except Exception as e:                                    # pragma: no cover - defensive
        add("warning", "breaker.stage_scope_unreadable",
            f"the gates' stage scope could not be read: {e}")

    except Exception as e:                                    # pragma: no cover - defensive
        add("error", "breaker.unreadable", f"automation gates could not be read: {e}")

    # A JOB DESCRIPTION THAT NAMES A GRADE IS A CLAIM, AND NOTHING CHECKED IT AGAINST THE AUTHORITY
    # TABLE. Measured live 2026-11-23: the CEO's own card said "your initial authority is G4 (the CEO
    # slot's `ceo_initial_max`)", and the authority table said G1 -- because `hire` writes the number
    # from the live autonomy policy (`supervised` gives `ceo_initial_max = 1`) while the PROSE was
    # hand-written at hire time and has no generator. Behaviour was correct (routing reads the table),
    # so nothing failed; the organization's own description of itself was simply wrong, and the
    # sentence an employee reads to decide what it may sign off was the one place nobody looked.
    #
    # The rule: if a job description names a grade, that grade must be the authority the table holds.
    # A mismatch is an error -- it is the employee's own instructions contradicting the mechanism
    # that enforces them, and an employee that believes it may sign off a G4 plan when it holds G1
    # will attempt it, be refused, and read the refusal as a bug.
    try:
        for _e in q("SELECT id, name, title, job_description, dept_id FROM employees "
                    "WHERE status IN ('active','probation')"):
            _m = re.search(r"authority is G(\d)", _e[3] or "")
            if not _m:
                continue
            _claims = int(_m.group(1))
            _held = k.org.authority_of(approver_ref(_e[0]), None)
            if _held != _claims:
                add("error", "card.authority",
                    f"{_e[1]}'s job description says its authority is G{_claims} but the authority "
                    f"table holds G{_held}: the card is hand-written prose with no generator, so it "
                    f"drifts the moment the autonomy profile changes. The employee will attempt work "
                    f"it may not sign off and read the refusal as a defect. Fix the card "
                    f"(`UPDATE employees SET job_description=...`) or the grant "
                    f"(`holon hr authority <emp> G{_claims} --reason <why> --force`)")
            parts["cards"] = parts.get("cards", 0) + 1
    except Exception as e:                                    # pragma: no cover - defensive
        add("error", "card.unreadable", f"a job description could not be checked: {e}")

    # A VACANT SLOT IS A DEPARTMENT THAT CANNOT DO ITS OWN WORK, AND `dept roles` HAS SAID SO FOR
    # DAYS WITH NOBODY READING IT. Measured live 2026-11-23: the executive bylaws declare a
    # `charter` slot holding `["steward"]`, and `steward` is the ONLY role that performs `repair`
    # and `retro`. No employee fills it -- Ava is head+planner, Uma researcher, Vik verifier -- and
    # the estate's own `dept roles executive` answers "profile executive — INCOMPLETE, charter
    # steward vacant (needs 1)". So every repair stage the organization routes to its head office is
    # unclaimable forever: 8 of them, all "Recurring finding: Incident: doctor reports X", all raised
    # on 11-18 and waiting since. One of them is a repair stage for the very `graph.unstaffed`
    # incident this check reports.
    #
    # The signal was complete and automated; the reader was missing. This is the round-73 pattern a
    # fourth time: a correct, tested mechanism with no automatic caller.
    try:
        from holon.execution import bylaws as _bylaws
        # ACTIVE ONLY, the way `Org.depts()` reads them. Measured 2026-11-24: `pioneer` is
        # `status='closed'` and this loop reported `slots.vacant` for it on every run -- "hire or
        # reassign to fill the slot" for a department that cannot be staffed. An error nobody can
        # act on is worse than silence: it trains the reader to skim the check that matters.
        for _d in q("SELECT slug, name, head_id FROM departments WHERE status='active'"):
            # A DEPARTMENT WITH PEOPLE AND NO HEAD. Measured 2026-11-24: `ops` carried 4 active
            # employees and `head_id` NULL, and NOTHING reported it. Bylaws maps HOD ->
            # departments.head_id; with the head gone nobody can hire, reassign or fire in that
            # department, even once the `hod` class exists. An EMPTY headless department is a
            # profile choice, not a defect -- the same rule the slots check applies.
            if not _d[2]:
                _n = q("SELECT count(*) FROM employees WHERE dept_id=(SELECT id FROM departments "
                       "WHERE slug=?) AND status IN ('active','probation')", _d[0])
                if _n and _n[0][0]:
                    # THE REMEDIATION NAMES WHO MUST ACT, not only what to run. `dept
                    # set-head` is chair-only and the phone has no equivalent, so a message
                    # that prints only the command sends the one reader who cannot run it
                    # away. A person at a terminal still gets the command.
                    add("error", "dept.headless",
                        f"{_d[1]} ({_d[0]}) has {_n[0][0]} active employees and no head, so "
                        "nobody can hire, reassign or fire in it. The Chair sets one: "
                        f"`holon dept set-head {_d[0]} <emp>`")
                continue
            _st = k.org.staffing(_d[0])
            if _st.get("complete"):
                continue
            _vac = [f"{s['slot']} ({'+'.join(s['roles'])}, needs {s['min']})"
                    for s in _st.get("slots", []) if not s.get("ok")]
            # Only the vacancy that matters: a vacant slot whose roles perform a stage some ready
            # work needs. A department with no executor slot and no ready execute work is a profile
            # choice, not a defect -- and the check above already reports work nobody can claim.
            _need = {r[1] for r in q("SELECT id, stage FROM tasks WHERE status='ready' AND stage IS NOT NULL")}
            _lost = sorted({st for s in _st.get("slots", []) if not s.get("ok")
                            for st in {x for role in s["roles"] for x in __import__("holon.core.vocab", fromlist=["ROLE_STAGES"]).ROLE_STAGES.get(role, [])}
                            if st in _need})
            if not _lost:
                continue
            add("error", "slots.vacant",
                f"{_d[1]} ({_d[0]}) cannot perform {', '.join(_lost)}: its profile declares "
                f"{'; '.join(_vac)} and nobody fills it, so ready work that needs {_lost[0]} is "
                f"unclaimable forever. `holon dept roles {_d[0]}` reports INCOMPLETE; hire or "
                f"reassign to fill the slot (`holon hr reassign --roles ...`) — this is a roster "
                f"gap, not a routing bug, and no code path can make the work move without it")
            parts["slots"] = parts.get("slots", 0) + 1
    except Exception as e:                                    # pragma: no cover - defensive
        add("error", "slots.unreadable", f"slot coverage could not be read: {e}")

    _mark("authority")
    # a work's workdir that no longer exists: the driver falls back to the run directory, so the
    # body runs against a directory with none of the inputs its plan names (measured 2026-10-21 on a
    # live instance: a recurring operation pointed at a scratchpad from a retired harness era, its body
    # spun on a dead path for an hour, and the work was only recovered by the lease sweep). Warn
    # rather than error: the run still works, but the job the operation was hired for does not.
    for r in q("SELECT id, title, workdir FROM tasks WHERE stage IS NOT NULL AND status='ready' "
               "AND workdir IS NOT NULL AND workdir<>''"):
        if not Path(r[2]).is_dir():
            add("warning", "workdir.missing",
                f"{r[1]} stage {r[0]} names workdir {r[2]!r}, which does not exist: the body will run in "
                "its run directory instead, with none of the inputs the plan expects")

    # A workdir INSIDE the instance that the LAST BACKUP does not carry (2026-10-25): the
    # durable output of a running operation would not ride the backup, on the one machine where
    # the organization exists nowhere else. Measured on the live instance: 19 tasks keep their
    # workdir under `$HOLON_HOME`, and the backup's fixed tree set named none of the operation
    # trees -- so what those operations wrote was left behind, silently, by a backup that
    # reported success.
    #
    # The backup now derives its trees from the works' own workdirs, so a backup taken NOW
    # carries them. The finding is therefore about the backup that exists, not about the rule:
    # the most recent backup's manifest must cover every tree a work names. An instance with
    # no backup at all is not this finding (the retention check owns that one).
    from holon.integrity import backup as _backup
    dest = (k.config.get("healing", {}) or {}).get("backup_to") or str(k.home.root / "backups")
    # A backup on the SAME DEVICE as the instance does not survive the device (2026-10-25).
    # BYLAWS §6 says it plainly -- "point it at another disk or a synced mount, or a dead
    # disk takes the backups too" -- and nothing checked whether it was. Measured on the
    # live instance: the backup directory is `$HOLON_HOME/backups`, the same btrfs pool as
    # the instance, so a dead disk took the organization with it.
    #
    # This is a WARNING, not an error: with no second disk the backup is still the best
    # thing available, and where the backups live is the operator's call. But the machine
    # must say it -- an operator cannot see a device boundary from inside the instance.
    # The finding names the setting that closes it.
    _dest_p = Path(dest).expanduser()
    if not _dest_p.exists():
        _q = _dest_p
        while not _q.exists() and _q != _q.parent:
            _q = _q.parent
        _dest_p = _q
    try:
        _same = os.stat(_dest_p).st_dev == os.stat(k.home.root).st_dev
    except OSError:
        _same = False
    if _same:
        add("warning", "backup.same_device",
            f"the backups go to {dest}, on the same device as the instance: a dead disk takes "
            "the backups with it -- set [healing] backup_to to another disk or a synced mount")
    latest = _backup.backups(dest)
    # **A BACKUP THAT COULD NOT CARRY EVERYTHING IS A FINDING, AND SO IS THE ABSENCE OF A
    # COMPLETE ONE.** Measured live 2026-11-12: `shutil.copytree` follows symlinks, so
    # career-pipeline's pooled `sub-systems/*` links -- RELATIVE links that only resolve
    # inside the organism tree -- raised `shutil.Error`, which is not an `OSError`, and the
    # copy died mid-way. No manifest was written, so `backups()` -- which filters on a
    # manifest -- reported ZERO backups, so this whole check had nothing to read and said
    # nothing. The only copy of the organization had been INCOMPLETE for THIRTEEN DAYS and
    # every guard read green.
    #
    # So the doctor asks three questions that the old one did not: is the latest backup
    # complete, is there a complete one at all, and HOW OLD is the newest one?
    #
    # The third is the one that would have caught the thirteen days. `settings.backup_ts`
    # records the last ATTEMPT, and it is written BEFORE the copy -- so a backup that failed
    # still looked fresh for a day. The manifest records what a copy actually carried, and
    # its age is the age of the organisation's last real copy.
    if latest:
        try:
            # The age is the age of the newest **COMPLETE** copy, not of the newest directory
            # that carries a manifest. Under the new backup code a failed tree still writes a
            # manifest, so an instance whose daily backup partially fails for thirteen days
            # has a fresh `latest[-1]` every single day -- and this check, reading it, would
            # never fire: the exact thirteen-day failure mode the check exists for, running
            # under the code that was supposed to end it.
            _complete = [d for d in latest
                         if json.loads((d / "manifest.json").read_text()).get("complete", True)]
            _newest = _complete[-1] if _complete else None
            _made = (json.loads((_newest / "manifest.json").read_text()).get("created_at") or "") if _newest else ""
            # `fromisoformat`, not `strptime`: the stamp ends in a `Z`, and a slice-and-format
            # pair gets the trailing character wrong and raises -- which the handler below
            # would have swallowed, leaving this check silent on exactly the state it exists
            # for. (It did, the first time.)
            _age_h = (datetime.now(timezone.utc) - datetime.fromisoformat(
                _made.replace("Z", "+00:00"))).total_seconds() / 3600
            _every = float((k.config.get("healing", {}) or {}).get("backup_every_h") or 0)
            if _newest and _every and _age_h > _every * 1.5 + 6:
                add("error", "backup.stale",
                    f"the last COMPLETE backup ({_newest.name}) is {int(_age_h)} hours old, and the backup "
                    f"is due every {int(_every)} hours: the organisation exists nowhere else, and its only copy "
                    "is stale. `settings.backup_ts` records the last ATTEMPT, not the last copy, so it does not "
                    "say this")
        except (OSError, ValueError, TypeError) as e:
            add("warning", "backup.unreadable",
                f"the last backup's manifest could not be read ({e}), so its age is unknown: the "
                "organisation's only copy is not being accounted for")
    if not latest:
        # backup directories exist but none carries a manifest: every one of them is a copy
        # that stopped half-way. That is worse than "no backup", because it looks like one.
        _dirs = sorted(p for p in Path(dest).expanduser().resolve().glob("holon-backup-*") if p.is_dir())
        if _dirs:
            add("error", "backup.incomplete",
                f"the newest of {len(_dirs)} backup directories ({_dirs[-1].name}) carries no manifest, and no "
                f"backup directory does: every copy stopped half-way, so the instance has NO complete copy of "
                f"itself. Take a backup and read what it says: `holon backup --to <dir>`")
    else:
        try:
            manifest = json.loads((latest[-1] / "manifest.json").read_text())
        except (OSError, ValueError):
            manifest = None  # a corrupt manifest: the backup's own verify owns that finding
        if manifest is not None:
            if not manifest.get("complete", True):
                names = ", ".join(sorted(f.get("tree", "?") for f in (manifest.get("failures") or [])))
                add("error", "backup.partial",
                    f"the last backup ({latest[-1].name}) could not carry everything: {names}. The "
                    "organization exists nowhere else, so a copy that is missing a tree is a "
                    "missing copy -- the manifest names what was left behind")
            carried = set(manifest.get("trees") or [])
            # **THE GUARD READS THE SAME DERIVATION THE BACKUP DOES.** It used to compare the
            # manifest against the workdirs a work happened to name -- so it could not see the
            # gap that mattered: measured live 2026-11-14, the backup carried 1 of 5 departments
            # and 0 of 13 capabilities, because no work had named them, and there is no source
            # anywhere else to regenerate a capability. One derivation, read by both, so the copy
            # and the guard cannot disagree about what the instance is made of.
            wanted = {t for t in _backup.instance_trees(k)
                      if (k.home.root / t).is_dir()} | {
                          t for t in _backup.in_home_workdirs(k) if (k.home.root / t).is_dir()}
            # **A workdir that is not on disk has nothing to carry** (2026-10-26): the live
            # instance names two operation workdirs that never ran, and the honest manifest
            # (fixed the same day) no longer lists them -- so this check fired with the
            # advice "take a new backup", which would never clear, because the backup
            # cannot copy a directory that does not exist. That case is `workdir.missing`'s
            # to name, not this one's: a work that points at a ghost directory is a work
            # whose inputs are gone, and the backup has nothing to do with it.
            # A top-level tree the instance holds that no rule carries: the backup is silent
            # about it, so nothing says it is missing. Named, so the next one is visible.
            for tree in _backup.unnamed_trees(k):
                add("warning", "backup.uncovered",
                    f"{tree}/ is a top-level tree this instance holds and no backup rule carries "
                    "it: it is not state the backup knows about, and nothing will bring it back. "
                    "Add it to backup.TREES if it is instance state")
            for tree in sorted(wanted - carried):
                add("warning", "backup.uncovered",
                    f"{tree}/ is inside the instance and a work names it as its workdir, but the last "
                    f"backup ({latest[-1].name}) does not carry it: what the operation writes there does "
                    "not ride `holon backup` -- take a new backup, or move the workdir outside the "
                    "instance")

    _mark("workdirs")
    # The operationalization backstop (2026-10-25 red-team): an ENABLED recurring schedule whose
    # lane needs a body, in a department where no active employee performs the stages it needs,
    # fires into a void — every firing sits ready with nobody to claim it. Measured on a real
    # imported instance: three departments, 26 pending approvals, zero employees, and an enabled
    # schedule reported by NOTHING until its first firing stranded. doctor sees the state however
    # the instance reached it (a forced enable, a fired employee, a transferred head), and the
    # heartbeat turns the error into an incident. The same predicate as the enable gate and the
    # proposal note (schedules.unstaffed_stages) — one rule, or the three would disagree. The
    # script lane is exempt: the kernel is its runner. An enabled script schedule whose workdir is
    # gone is the same seam one layer down (the kernel silently substitutes the run dir, F6).
    from holon.execution.schedules import unstaffed_stages, staffing_note
    for r in q("SELECT s.id, w.dept_id, o.body, w.title, w.workdir FROM schedules s "
               "JOIN tasks p ON p.id = s.template_id JOIN tasks w ON w.id = p.parent_id "
               "JOIN outputs o ON o.task_id = p.id WHERE s.kind='recurring' AND s.enabled=1"):
        try:
            body = json.loads(r[2]) or {}
        except (json.JSONDecodeError, TypeError):
            continue
        lane = body.get("lane") or "full"
        if unstaffed_stages(w, r[1], lane):
            add("error", "schedule.unstaffed",
                f"enabled schedule {r[0]} ({r[3].removeprefix('Operation: ')}, lane {lane}): "
                + staffing_note(w, r[1], lane, k.home))
        # The workdir check only makes sense for a schedule that RUNS a command, so it asks the
        # same extractor the pre-flight does rather than a second reading of the body.
        if lane == "script" and operation_commands(body):
            wd = r[4]
            if wd and not Path(wd).is_dir():
                add("warning", "schedule.workdir",
                    f"enabled script schedule {r[0]} ({r[3].removeprefix('Operation: ')}) names workdir "
                    f"{wd!r}, which does not exist: the kernel will run its command in the run "
                    "directory instead (F6, 2026-10-25)")

    # THE CLOCK COLUMNS HAD NO READER AT ALL. Measured while red-teaming this design (2026-11-15):
    # `grep next_run_at|last_run_at integrity/doctor.py` returned nothing. Every schedule check
    # above is about whether the work CAN be done — staffing, a workdir, a wake — and none is
    # about whether the row will ever fire. So an enabled schedule with `next_run_at` NULL (the
    # outside-reach import path writes one) or days in the past was invisible to every guard, and
    # the "this job runs daily" claim was unverifiable.
    #
    # The query reads `schedules` DIRECTLY, not through the JOIN above: that one is INNER, so a
    # schedule whose plan or output row is missing — the exact state `schedule.dead` exists to
    # name — is silently dropped by it. A check that can only see healthy rows is not a check.
    from holon.execution.cron import Cron, CronError
    from holon.execution.schedules import _parse as _parse_next
    _now = datetime.now(timezone.utc)
    for r in q("SELECT id, cron, next_run_at, last_run_at, missed, failure_streak FROM schedules "
               "WHERE enabled=1 AND event IS NULL"):
        sid, cron, nxt, last, missed, streak = r[0], r[1], r[2], r[3], r[4], r[5]
        if not nxt:
            add("error", "schedule.stalled",
                f"enabled schedule {sid} ('{cron}') has no next fire: it can never fire, and nothing "
                "else reports it (`holon schedule cron <id> \"<cron>\"` recomputes it from now)")
            continue
        try:
            grace = Cron(cron).period_after(_parse_next(nxt)) * 2
        except (CronError, ValueError, TypeError):
            continue  # an unparseable clock is not this check's finding; lint owns the expr
        if _parse_next(nxt) < _now - grace:
            add("error", "schedule.stalled",
                f"enabled schedule {sid} ('{cron}') was due at {nxt} and is still 'next': the clock "
                f"is not advancing it (over {grace} past its own cadence). The heartbeat has either "
                "stopped (`heartbeat.stale`) or this row is one the tick cannot process")
        if missed:
            # `missed` is CUMULATIVE downtime windows (see `Schedules._missed`: a 10-minute
            # threshold), not a live count. The old text -- "slept through N window(s) since
            # {last}: the heartbeat was not ticking" -- is FALSE whenever the clock is current and
            # the N accumulated during a PAST outage; it sent the operator after a dead clock that
            # was not dead. Name the real cause: a live refusal from the dispatch ledger if there
            # is one, else historical downtime; only claim a dead clock when the last fire is
            # itself stale.
            _ref = q("SELECT why FROM dispatches WHERE schedule_id=? AND outcome='refused' "
                     "ORDER BY spawned_at DESC LIMIT 1", sid)
            _why = _ref[0][0] if _ref else None
            _recent = bool(last) and _parse_next(last) is not None and _parse_next(last) > _now - grace
            if _why and _recent:
                add("warning", "schedule.refused",
                    f"schedule {sid} ('{cron}') last fired {last} and was refused: {_why}. "
                    f"It has missed {missed} window(s) cumulatively (recorded, not replayed)")
            elif _recent:
                add("warning", "schedule.missed",
                    f"schedule {sid} ('{cron}') missed {missed} window(s) during past downtime; it "
                    f"last fired {last} and the clock is current (the windows are recorded, not replayed)")
            else:
                add("warning", "schedule.missed",
                    f"schedule {sid} ('{cron}') has missed {missed} window(s) and last fired "
                    f"{last or 'never'}: the heartbeat is not advancing it")
        if streak:
            add("warning", "schedule.failing",
                f"schedule {sid} ('{cron}') has failed {streak} firing(s) in a row")

    # THE PRE-FLIGHT THE HEARTBEAT ONLY DOES AT FIRE TIME. `_fire_recurring` refuses a command that
    # does not resolve — but only once the schedule is DUE, so a dead command costs a firing before
    # anyone is told. `lint` already resolves every enabled operation's command (`ref.command`), and
    # it is not in `tick`'s triggers and not here, so the check existed and never ran where it
    # matters. This is that check, over the same rows, ahead of the fire.
    from holon.execution.service import command_resolves
    for r in q("SELECT s.id, s.cron, w.title, o.body FROM schedules s "
               "LEFT JOIN tasks p ON p.id = s.template_id LEFT JOIN tasks w ON w.id = p.parent_id "
               "LEFT JOIN outputs o ON o.task_id = p.id WHERE s.kind='recurring' AND s.enabled=1"):
        sid, cron, title, body_raw = r[0], r[1], r[2] or r[0], r[3]
        if not body_raw:
            add("error", "schedule.dead",
                f"enabled schedule {sid} ({title.removeprefix('Operation: ')}) has no approved output: "
                "there is nothing for it to run (the firing now refuses, but the row stays armed)")
            continue
        try:
            body = json.loads(body_raw) or {}
        except (json.JSONDecodeError, TypeError):
            continue
        # THE SAME EXTRACTOR THE KERNEL USES. Reading only `body.command` missed an operation
        # whose steps carried the command, so the doctor reported a schedule healthy that the
        # kernel's pre-flight would refuse -- two readers, one question, two answers.
        for cmd in operation_commands(body):
            if cmd and not command_resolves(cmd):
                add("error", "schedule.dead",
                    f"enabled schedule {sid} ({title.removeprefix('Operation: ')}) runs `{cmd}`, "
                    "which does not resolve on this machine: its next firing is refused and the "
                    "schedule is turned off by the kernel — fix the command or disable the row")

    # A SCHEDULE THAT SKIPS EVERY FIRING IS A SCHEDULE THAT DOES NOTHING, and until now nothing
    # read it. Measured live 2026-11-20: an operation on a 6-hourly clock had been skipped on every
    # firing while every health figure read green -- `failure_streak` 0 (a skip calls no
    # `record_outcome`), `next_run_at` advancing (so `schedule.stalled` cannot fire), and an event
    # saying `skipped: ...` that NO READER CONSUMED. The trace was complete; the sensor was not.
    #
    # TWO SKIPS ARE NOISE: a job whose previous instance is still running is slow, not stopped.
    # And a disabled row already says why, so it is not counted again.
    # A LEFT JOIN, not an INNER: a schedule whose template row is missing or whose plan has no
    # parent is exactly the row that skips every firing, and dropping it here would make the
    # sensor blind to its own population -- the "no reader consumed it" defect, recreated inside
    # the reader that was written to close it.
    # BOTH KINDS, NOT ONLY `recurring`. This loop read `WHERE s.kind='recurring'`, so the one check
    # that consumes `skipped:` events was structurally blind to every WAKE schedule -- MEASURED
    # 2026-11-24: 73 schedules were refused for circuit-breaker reasons 108 times each in 24 hours
    # (every fifteen minutes, all day, the same gated work) and every one of them was `kind='wake'`,
    # against 86 enabled wake schedules out of 116 enabled schedules in total. The refusals were
    # recorded faithfully; no reader consumed them for that kind, which is the round-137 shape --
    # a trace complete and a sensor absent -- recreated inside the sensor written to close it.
    #
    # A wake schedule has no template, so `_tpl` stays None and `_since` stays None; the count then
    # covers the row's whole life. That is the conservative reading for a wake, which has no
    # "recovered since" run to anchor on: its evidence of recovery is a dispatch that happened.
    for r in q("SELECT s.id, w.title FROM schedules s "
               "LEFT JOIN tasks p ON p.id=s.template_id "
               "LEFT JOIN tasks w ON w.id=p.parent_id WHERE s.enabled=1"):
        sid = r[0]
        # ONLY SKIPS THE SCHEDULE HAS NOT SINCE RECOVERED FROM. MEASURED LIVE 2026-11-23: this
        # counted every `skipped:` event over the row's WHOLE LIFE with no window, so
        # `company-kb-regrade` -- which skipped 8 times between 11-12 and 11-19 against one stuck
        # instance, then SUCCEEDED at 07:41 on 11-23 with `failure_streak` back to 0 -- was still
        # reported as "the firing itself is failing". The rule as written says a schedule that skips
        # EVERY firing does nothing; the code asked whether it had ever skipped twice.
        #
        # The recovery evidence is a successful RUN, not an event: `_fire_recurring` writes a
        # `skipped:` event when the previous instance is open, and otherwise instantiates the
        # template directly -- so a firing that worked leaves a run on the template and no
        # schedule-keyed row at all (`dispatches` holds 0 rows for this schedule despite 3 runs and
        # 8 skips). Reading `dispatches` here is what made the first version of this fix return
        # "no successful run" for a schedule that had succeeded four hours earlier.
        _tpl = (q("SELECT template_id FROM schedules WHERE id=?", sid) or [[None]])[0][0]
        _since = None
        if _tpl:
            _ok = q("SELECT max(r.started_at) FROM runs r JOIN tasks t ON t.id=r.task_id "
                    "WHERE t.requested_by=? AND r.status='succeeded'", f"recurring:{_tpl}")
            _since = _ok[0][0] if _ok and _ok[0][0] else None
        # `q(sql, *args)` takes each parameter as its OWN argument (it forwards `*a`), so passing a
        # tuple binds a 5-tuple into one slot and sqlite raises "type 'tuple' is not supported".
        if _since:
            n = q("SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
                  "AND note LIKE 'skipped: %' AND ts > ?", sid, _since)[0][0]
        else:
            n = q("SELECT count(*) FROM events WHERE entity='schedule' AND entity_id=? "
                  "AND note LIKE 'skipped: %'", sid)[0][0]
        if n >= 2:
            # SAY THE ACTUAL CAUSE, OR SAY NONE. This message used to assert one -- "the previous
            # instance is still open (schedule.nowake), so the operation is waiting on work it never
            # finishes" -- and measured live 2026-11-23 that was false for 11 of the 13 rows it
            # fired on. Their instance was open, and it was waiting on an APPROVE stage routed to the
            # Chair, which no autonomous path claims. The work will finish; only the Chair can finish
            # it. A rule that names the wrong cause sends the operator to `schedule.nowake` for a
            # condition that has nothing to do with it -- the round-59 shape (two mechanisms, one
            # name) and the same failure as the plan/permission misdiagnosis in round 83.
            #
            # So read the blocking stage instead of assuming it. An approve is the Chair's to sign;
            # anything else is genuinely work the instance is sitting on.
            # `recurring:<template id>` is how a recurring instance names its origin -- the same key
            # `schedule.nowake` uses. Passing the bare id finds nothing and falls through to the
            # generic wording, which is how the first version of this fix still printed the old text.
            _tpl = (q("SELECT template_id FROM schedules WHERE id=?", sid) or [[None]])[0][0]
            _found = (q("SELECT id FROM tasks WHERE stage IS NULL AND requested_by=? "
                        "AND status NOT IN ('done','failed','cancelled') "
                        "ORDER BY created_at LIMIT 1", f"recurring:{_tpl}")
                      if _tpl else [])
            _prev = _found[0][0] if _found else None
            _stage = None
            if _prev:
                # `_prev` is already the id; indexing it took its first character, so the
                # query matched nothing and every row fell through to the generic wording.
                _row = q("SELECT stage FROM tasks WHERE parent_id=? AND status='ready' "
                         "ORDER BY rowid LIMIT 1", _prev)
                _stage = _row[0][0] if _row else None
            if _prev is None:
                # A schedule whose instance is NOT open is not `schedule.nowake` at all -- measured
                # live 2026-11-23, `company-kb-regrade` had no open instance and the message still
                # said the previous one was still open. It is skipping for a cause this rule does not
                # know, so say that instead of naming one.
                #
                # BUT THIS RULE NO LONGER HAS TO GUESS, AND FOR A WAKE IT NOW WOULD. Round 165's
                # writer puts the refusal's own sentence in the event ("skipped: no claimable work",
                # "skipped: the only work it could claim is held by the circuit breaker"), so a wake
                # that FIRED and found nothing is not "the firing itself is failing" -- the firing
                # worked and the dispatch was refused. MEASURED 2026-11-24: 25 wake schedules landed
                # in this arm the moment those events became visible, all misdescribed.
                _last_skip = (q("SELECT note FROM events WHERE entity='schedule' AND entity_id=? "
                                "AND note LIKE 'skipped: %' ORDER BY seq DESC LIMIT 1", sid)
                              or [[None]])[0][0] or ""
                _reason = _last_skip.removeprefix("skipped: ").strip()
                _why = (f"its most recent firing was REFUSED rather than failing: {_reason}"
                        if _reason else
                        "no instance of this schedule is open and no `skipped:` event says why "
                        "-- read the schedule's own last events")
            elif _stage == "approve":
                # READ THE APPROVER, DO NOT ASSERT IT. This arm hardcoded "routed to the Chair,
                # which no autonomous path claims", and measured live 2026-11-26 that was FALSE for
                # the rows it fired on: their blocked approve stages named `emp:Ava` and
                # `emp:OPP-lead`, both ACTIVE and both claimable. The rule read the blocking STAGE
                # but not the blocking APPROVER -- the same "read the cause, do not assume it"
                # failure this arm was itself rewritten for in round 86, stopping one field short.
                # A message that names the wrong cause sends the operator to a queue that is not
                # blocked, and it is the false cause they then trust.
                _ap = (q("SELECT approver FROM tasks WHERE parent_id=? AND stage='approve' "
                         "AND status='ready' ORDER BY rowid LIMIT 1", _prev) or [[None]])[0][0]
                if _ap == vocab.CHAIR:
                    _why = ("its previous instance is open on an APPROVE stage the Chair must sign, "
                            "and no autonomous path can -- it finishes when you do")
                elif _ap:
                    _who = (q("SELECT name FROM employees WHERE id=?",
                              (_ap.split(":", 1)[1] if _ap.startswith("emp:") else None))
                            or [[_ap]])[0][0]
                    _why = (f"its previous instance is open on an APPROVE stage routed to "
                            f"{_ap} ({_who}), who is active and may claim it -- the firing is "
                            f"waiting on a live approver, not on you")
                else:
                    _why = ("its previous instance is open on an APPROVE stage with no approver "
                            "named at all (mint wrote no one): read the stage's row")
            else:
                _why = ("the previous instance is still open "
                        f"{'on stage ' + _stage if _stage else ''} (schedule.nowake), so the "
                        f"operation is waiting on work it never finishes")
            add("error", "schedule.skipping",
                f"enabled schedule {sid} ({(r[1] or sid).removeprefix('Operation: ')}) has "
                f"skipped {n} windows and started none: {_why}")

    _mark("schedules")
    # WHY A RUN FAILED, AND WHETHER ANYONE CAN STILL TELL. Measured 2026-11-15:
    # `grep -cE "failure_class|failure_streak|backed_off" integrity/doctor.py` returned 0. The class
    # is written on every failed run and nothing ever read it, so "the job fails nightly" had no
    # surface at all: the incident generator opens an incident for a streak, but a single failure a
    # day, forever, is not a streak and was reported nowhere.
    _runq = ("SELECT failure_class, failure_evidence, log_path FROM runs "
             "WHERE status IN ('failed','timeout')")
    _unexplained = q(f"{_runq} AND (failure_class='unknown' OR failure_class IS NULL) "
                     "AND (failure_evidence IS NULL OR failure_evidence='')")
    if _unexplained:
        add("warning", "failure.undiagnosable",
            f"{len(_unexplained)} failed run(s) carry no cause and no evidence: the log was gone "
            "before the class was read, or it said nothing. `holon run log <id>` reads what is left")
    _lost = q(f"{_runq} AND failure_class IS NOT NULL AND "
              "failure_evidence IS NULL AND log_path IS NOT NULL")
    _gone = [r for r in _lost if not Path(r[2]).exists()]
    if _gone:
        add("warning", "failure.evidence_lost",
            f"{len(_gone)} failed run(s) have a cause class but no evidence and no log: the run "
            "directory was collected, so the class can no longer be checked (migration 0030 keeps "
            "the deciding line beside the class from now on)")

    _mark("failures")
    # ── the adopted estate ───────────────────────────────────────────────────────────────────
    # The registry records foreign units so one call can see every automation on the machine. These
    # are the three things it can be wrong about, and none of them is visible from inside either
    # scheduler: a unit nobody has looked at, two automations that do the same job, and work parked
    # in the wrong tier.
    try:
        from holon.execution import automations as _auto
        _adopted = _auto.list_all(k, tier="adopted")
    except sqlite3.OperationalError as e:
        # NARROW ON PURPOSE. A pre-0031 instance has no table, and that is the only absence this
        # swallow is for. `except Exception` also ate a schema typo or a bad join in `list_all` and
        # silently disabled all three checks below, so the next bug there would read as "nothing to
        # report" — the exact failure this layer exists to remove.
        _adopted = [] if "adopted_automations" in str(e) else (_ for _ in ()).throw(e)
    _stale = []
    for r in _adopted:
        if not r["last_seen_at"]:
            _stale.append(f"{r['ref']} (never observed)")
            continue
        try:
            seen = _parse_next(r["last_seen_at"])
        except (TypeError, ValueError):
            _stale.append(f"{r['ref']} (unreadable last_seen_at)")
            continue
        if _now - seen > _auto.UNSEEN_GRACE:
            _stale.append(f"{r['ref']} (last seen {r['last_seen_at'][:19]})")
    if _stale:
        add("warning", "automation.unseen",
            f"{len(_stale)} adopted automation(s) have not been observed recently — the registry is "
            "reporting an assumption, not a fact: " + "; ".join(_stale[:6])
            + ("; and more" if len(_stale) > 6 else "")
            + ". Run `holon automation reconcile` (it must run as the kernel's user: an agent cannot "
              "execute systemctl)")

    # Two automations, one job. The exact shape this registry exists to catch: a Holon schedule and
    # a systemd unit doing the same thing, each looking healthy in its own scheduler.
    #
    # KEYED ON THE JOB, NOT ON THE WORDS — AND ONE JOB AT TWO CLOCK TIMES IS BY DESIGN.
    #
    # The first version keyed on the title, and on the live instance that produced 5 groups of which
    # 4 were FALSE POSITIVES: the daily quotes run at 00:30 AND 15:30 off ONE approved plan, and the
    # script picks its theme from the hour (`day-start` before noon, `day-end` after). That is the
    # intended shape — one job, two fires — not a duplicate. A check that flags the design's own
    # pattern cries wolf, and a check that cries wolf is a check that gets muted.
    #
    # So a duplicate is either the SAME job at the SAME clock time, or the same purpose on TWO
    # DIFFERENT jobs. Measured live 2026-11-15: of the 5 groups the title key named, exactly one
    # (`reddit job-lead scan`, two different plans) is a real duplicate; `company-kb-regrade`,
    # `daily quotes`, `wake uma` and `wake tess` were all one job or one employee with two rows.
    # R1: THE GROUPING IS ONE RULE, SHARED. `automations.duplicate_groups` computes it, so this check
    # that names the waste and the `lifecycle dedup` command that removes it can never disagree. The
    # rule's own history — why the title key cried wolf — travels with the helper rather than being
    # re-learned here, and a missing source remains the only absence it absorbs.
    # A RETIRED ROW IS A RESOLVED DEFECT, NOT A LIVE ONE. `dedup_apply` retires the redundant
    # extras, and `_retired_automations` already stops them firing — so a group whose only remaining
    # rows are retired is the fix, not the finding. The first version counted them anyway, so the
    # runbook's acceptance ("doctor reports 0 after the apply") could never be met: the rows stayed
    # in `schedules`, so the grouping stayed, so the warning stayed red forever. The check counts the
    # rows that CAN still fire, which is the question the finding is actually asking.
    try:
        # A RETIRED ROW IS A RESOLVED DEFECT, NOT A LIVE ONE. `dedup_apply` retires the redundant
        # extras and `_retired_automations` already stops them firing, so a group whose only
        # remaining rows are retired is the fix, not the finding. The first version counted them
        # anyway, so this acceptance — "doctor reports 0 after the apply" — could never be met: the
        # rows stay in `schedules`, the grouping stays, and the warning stays red forever after the
        # waste is gone. The check counts the rows that can still fire, which is the question the
        # finding is actually asking.
        # RETIRED only, not "proposed": a proposed automation is not live YET, but two proposed
        # rows that would fire the same job twice once approved are still a duplicate worth naming.
        # `_retired_automations` conflates the two for the tick's own "must not fire" question; this
        # question is different, so it uses the narrower set.
        _dead = ({r["ref"] for r in k.lifecycle.by_state("retired")}
                 if k.lifecycle is not None else set())
        _groups = []
        for _g in _auto.duplicate_groups(k):
            _live = [r for r in _g["refs"] if r not in _dead]
            if len(_live) < 2:
                continue                     # at most one live row: nothing is firing twice
            if _g["kind"] == "same_firing":
                _groups.append(_g)
            else:
                # same purpose: the finding is about two DIFFERENT jobs, so count the live ones
                _live_jobs = {_g["jobs_by_ref"][r] for r in _live}
                if len(_live_jobs) > 1:
                    _groups.append(_g)
    except sqlite3.OperationalError:
        # NARROW, for the same reason as before: a missing table is the one absence to absorb; a bug
        # in the shared rule must reach the reader rather than disabling the check silently.
        _groups = []
    for _g in _groups:
        if _g["kind"] == "same_firing":
            add("warning", "automation.duplicate",
                f"{len(_g['refs'])} automations are the same job ({_g['job']}) at the same clock time "
                f"({_g['clock'] or 'no clock'}): {', '.join(_g['refs'])} — one of them is redundant "
                "(`holon lifecycle dedup` proposes retiring the extras)")
        else:
            add("warning", "automation.duplicate",
                f"{len(_g['jobs'])} different jobs declare the same purpose ({_g['purpose']!r}): "
                f"{', '.join(_g['refs'])} — one job is probably being done twice. If both are wanted, "
                "rename one's purpose so the difference is visible (`holon lifecycle dedup` proposes "
                "nothing for this case: which one is right is a judgement, not a rule)")

    _redundancy_sweep(k, add)

    # Work in the wrong tier: a systemd unit that calls the kernel is an operation wearing a unit
    # file, and it has no approval, no ledger and no isolation.
    for r in _adopted:
        if r["backend"] == "crontab":
            continue
        # THE COMMAND LIVES IN THE SERVICE UNIT, NOT THE TIMER. This read the `.timer` file, where
        # `ExecStart` never appears — measured on the one adopted row: `loo-events-notify.timer` has
        # zero `holon` mentions, `loo-events-notify.service` has the command. The check was
        # decorative, and its test passed only because it wrote the text into a `.timer`, a shape
        # that does not occur.
        body = _unit_command_text(r)
        if body is None:
            continue
        # THE HEARTBEAT IS THE ONE UNIT THAT CANNOT BE INSIDE THE KERNEL. `holon-tick.timer` runs
        # `holon tick`, which is what fires every other schedule — putting the clock inside the thing
        # it drives is not a tier error, it is the only way the design can work. Flagging it made the
        # check fire on the kernel's own bootstrap on every run, which is how a check gets muted.
        if r["backend"] == "systemd-user" and r["ref"] == "sys:holon-tick.timer":
            continue
        # A `permanent-*` disposition IS the recorded answer to this check: the row stays on the
        # operator plane by decision (credentials, channel ingress, the N-1 backstop), not by
        # neglect — re-arguing it every doctor run is how a true finding gets muted. Only an
        # `internalize-candidate` (or unclassified legacy row) is still being asked the question.
        if r.get("disposition") in ("permanent-systemd", "permanent-watchdog"):
            continue
        if _runs_a_holon_command(body):
            # The message names the DESTINATION COMMAND, not only the destination. The finding is
            # "this work is in the wrong tier", and the governed tier has exactly one door --
            # `holon operation add --lane script` -- which the reader had to discover for
            # themselves. Every other check in this family names the command that fixes it
            # (`schedule.nowake` names `schedule enable`, `schedule.nowork` names the check), and
            # the ledger's law is that a message naming a fix names the fix that WORKS. Verified
            # against a real instance: this form is accepted, opens an approval, and on approval
            # runs the command with no body -- zero sessions, which is the point of the tier.
            add("warning", "automation.mis-tiered",
                f"adopted automation {r['ref']} runs a `holon` command: that is WORK, and work belongs "
                "in the kernel's tier (an approved operation with a ledger, a lane and isolation), "
                "not in a unit file nobody approves. Move it with `holon operation add --cron "
                "'<its cadence>' --lane script --command '<its command>' --intent '<why>' --dept "
                f"<its dept> '<{r['purpose']}>'`, then approve it and retire the unit")

    # ── the two-plane registry's three blind spots (2026-12-08) ──────────────────────────────
    # A dual pair is a native schedule and an adopted unit running the SAME script: whichever
    # clock fires second does the work twice. The guard on `schedule enable`/`insert` refuses to
    # LIGHT the native half; this check names the pairs that already exist — an `on` native row
    # beside an active or `permanent-*` adopted row is an error (it can fire twice TODAY), an `off`
    # one beside a permanent row is the latent shape the guard now refuses to create.
    try:
        _pairs = _auto.dual_pairs(k)
    except (OSError, ValueError, sqlite3.OperationalError):
        _pairs = []
    _by_ref = {r["ref"]: r for r in _adopted}
    for _p in _pairs:
        _a = _by_ref.get(_p["adopted"]) or {}
        _disp = _p.get("disposition") or "internalize-candidate"
        _state = "unknown"
        if _a.get("backend") in ("systemd-user", "systemd-system") and _a.get("unit"):
            try:
                _state = _auto.host_state(_a["backend"], _a["unit"])
            except Exception:
                _state = "unknown"
        _owns = _disp in ("permanent-systemd", "permanent-watchdog") or _state == "active"
        if not _owns:
            continue
        # `same_args` is the certainty grade: identical invocation = the double-fire itself
        # (error when both clocks can fire). Same script, different flags is the REVIEW shape —
        # a `--check` preflight is a different job, but only a human can be sure it never sends.
        _certain = _p.get("same_args", True)
        _msg = (f"{_p['native']} (native, {_p['native_state'] or 'unknown'}) and {_p['adopted']} "
                f"(adopted {_a.get('backend') or '?'}, {_disp}, host {_state}) run the same script "
                f"({_p['script']}"
                + ("" if _certain else f"; native args `{_p.get('native_args')}` vs unit args "
                                      f"`{_p.get('unit_args')}` — different invocation, verify "
                                      "it is not a second firing")
                + "): one of them is redundant — retire the adopted row "
                "(`holon automation retire`) or the schedule (`holon schedule disable`), never both live")
        add("error" if _certain and _p.get("native_state") == "on" and _state == "active"
            else "warning", "automation.dual_pair", _msg)

    # An estate timer nobody adopted is a blind spot by definition: the registry's whole claim is
    # "one call sees every automation", and a live `holon-*` (or configured-prefix) timer outside
    # `adopted_automations`, `LEGACY_UNITS` and the retired set is one it cannot see. The kernel's
    # own units are named here because they are kernel facts, not host facts; everything else the
    # prefixes match must be adopted or classified.
    try:
        _udir = _auto._systemd_user_dir()
        _prefixes = [str(p) for p in
                     ((k.config.get("automations") or {}).get("untracked_timer_prefixes") or ["holon-"])]
        try:
            from holon.cli.supervisor import LEGACY_UNITS, WATCHDOG_UNITS
            _known = set(LEGACY_UNITS) | set(WATCHDOG_UNITS) | {"holon.service"}
        except Exception:
            _known = {"holon-tick.timer", "holon-tick.service", "holon-broker.service",
                      "holon-runner.service", "holon-watchdog.service", "holon-watchdog.timer",
                      "holon.service"}
        _tracked = {(_a.get("unit") or "") for _a in _adopted}
        _untracked = []
        if _udir.is_dir():
            for _t in sorted(_udir.glob("*.timer")):
                if _t.name in _known or _t.name in _tracked:
                    continue
                if any(_t.name.startswith(p) for p in _prefixes):
                    _untracked.append(_t.name)
        if _untracked:
            add("warning", "automation.untracked_timer",
                f"{len(_untracked)} live systemd-user timer(s) match the estate prefixes but are in "
                "no registry the kernel reads: " + ", ".join(_untracked[:8])
                + ("; and more" if len(_untracked) > 8 else "")
                + ". Adopt each (`holon automation adopt --backend systemd-user --unit <name>`) and "
                  "classify it (`holon automation classify <ref> --disposition …`), or widen "
                  "[automations] untracked_timer_prefixes if it is not this estate's")
    except (OSError, sqlite3.OperationalError):
        pass    # no unit dir / no config: nothing to scan, nothing invented

    # An adopted row whose host unit is dead is drift the registry used to swallow: `last_seen`
    # stops moving, `automation.unseen` eventually fires — but 'the timer was disabled' and 'the
    # registry is stale' are different facts, and only the host can say which. `host_state`
    # answers it; 'unknown' (systemctl unreachable) is never reported as dead.
    _dead_rows = []
    for _a in _adopted:
        if _a.get("backend") not in ("systemd-user", "systemd-system") or not _a.get("unit"):
            continue
        try:
            _hs = _auto.host_state(_a["backend"], _a["unit"])
        except Exception:
            continue
        if _hs in ("inactive", "failed", "missing"):
            _dead_rows.append(f"{_a['ref']} (host {_hs})")
    if _dead_rows:
        add("warning", "unit.adopted_inactive",
            f"{len(_dead_rows)} adopted automation(s) name a host unit that is not running: "
            + "; ".join(_dead_rows[:8]) + ("; and more" if len(_dead_rows) > 8 else "")
            + ". If the unit is retired for good, `holon automation unadopt <ref>`; if it should "
              "fire, fix the unit — the registry row alone fires nothing")

    _mark("adopted")
    # The wake hole (2026-10-26 audit, G2): an employee nothing wakes cannot work, and
    # the check above filters `kind='recurring'` -- so the condition that backstop exists to
    # surface was invisible to it. Measured on the live instance: 7 active employees and 0 wake
    # schedules, and nothing said so.
    #
    # Two provable states, two findings, and the boundary between them is not a guess:
    #   * **dead wake** (an error naming the employee): the employee HAS wake schedules and
    #     every one is dead -- either disabled, or naming a stage its roles no longer perform
    #     (`hr reassign` changes roles without revalidating schedules, so a wake schedule can
    #     die after the fact). The drift is local and provable, and nothing else surfaces it.
    #   * **no wake anywhere** (one error naming the instance): no active employee has a live
    #     wake schedule. The kernel does claim ready work itself (`holon tick` dispatches a
    #     stage for an employee), so a body with no clock is not by itself unfireable -- but an
    #     instance where NO body has one is an instance where no clock can wake anyone, which is
    #     the state the live instance was in and nothing reported.
    # Both name the command that fixes them. An employee with a live wake schedule is silent
    # (not folded into the instance-level finding): a check that cried wolf on a healthy
    # instance would be ignored (the failure mode the ledger records most often). The systemic
    # branch also requires that the instance has ANY clock at all (a wake or recurring
    # schedule): an instance with no schedules is pre-clock, and arming its first one is the
    # Chair's act, not a defect for the heartbeat to escalate.
    from holon.core import vocab as _vocab
    _employees = q("SELECT id, name, roles FROM employees WHERE status IN ('active','probation')")
    _any_clock = q("SELECT 1 FROM schedules WHERE kind IN ('wake','recurring') LIMIT 1")
    _unwoken = []
    for emp in _employees:
        try:
            roles = json.loads(emp[2] or "[]")
        except (json.JSONDecodeError, TypeError):
            roles = []
        stages = {s for r in roles for s in _vocab.ROLE_STAGES.get(r, ())}
        wakes = [w for w in q("SELECT id, stage, cron, enabled FROM schedules WHERE kind='wake' "
                              "AND employee_id=?", emp[0])]
        # a wake schedule with no stage wakes the employee for any stage its roles allow; one
        # with a stage is live only while the employee still performs that stage.
        live = [w for w in wakes if w[3] and (not w[1] or w[1] in stages)]
        if live:
            continue
        _unwoken.append((emp, roles, stages, wakes))
    # THE OTHER HALF, and it was missing: a body with a live clock and no claimable work.
    # The `schedule.nowake` check asks "can a clock wake this body", and a guard that passes
    # is a guard the reader trusts. Measured 2026-11-12 on the live instance: 19 wake schedules
    # enabled, `schedule.nowake` silent, and **39 research nodes and 22 plan nodes sitting
    # `ready`** while bodies were woken into stages with nothing to claim — one task re-claimed
    # 15 times. The fire rate was the measurement, not the outcome.
    #
    # So: an employee whose wake is live AND who has no claimable task in the stages the wake
    # names is a clock that wakes a body to do nothing. It is a WARNING, not an error — a body
    # with no work today is not broken, and crying wolf on it is the failure mode the ledger
    # records most often. It is reported so the Chair can see the distinction between "the
    # instance runs" and "the instance wakes".
    _claimable = q("SELECT id, stage FROM tasks WHERE status='ready'")
    for emp in _employees:
        try:
            roles = json.loads(emp[2] or "[]")
        except (json.JSONDecodeError, TypeError):
            roles = []
        stages = {s for r in roles for s in vocab.ROLE_STAGES.get(r, ())}
        live = [w for w in q("SELECT id, stage, cron, enabled FROM schedules WHERE kind='wake' "
                             "AND employee_id=?", emp[0]) if w[3] and (not w[1] or w[1] in stages)]
        if not live:
            continue
        # The STAGE THIS WAKE NAMES, not "any stage the body performs": the wake dispatches
        # that body into that stage, and a body with plenty of research work and no plan work
        # is still woken into an empty plan stage. Measuring "any work at all" was the coarse
        # version that missed the failure entirely.
        idle = live[0][1] or (sorted(stages)[0] if stages else None)
        if idle and not any(s == idle for _i, s in _claimable):
            note = (f"employee {emp[0]} ({emp[1]}) has a live wake schedule ({live[0][0]}, "
                    f"{live[0][2]}) and no ready task in the stages it performs "
                    f"({', '.join(sorted(stages)) or 'none'})"
                    + (f"; the wake names '{idle}'" if live[0][1] else "")
                    + ": the clock wakes a body to do nothing. Either it has work that is stuck in a "
                      "non-ready stage, or the department has none — check before arming more "
                      "schedules")
            add("warning", "schedule.nowork", note)
        # A WAKE PER STAGE, NOT ONE WAKE FOR THE WHOLE BODY. `live[0]` above asks only whether the
        # FIRST wake's stage has work, and a body with any wake at all skipped the check entirely --
        # so a body woken for `execute` and never for `plan` looked healthy while every plan stage
        # in its department went unclaimed. Measured live 2026-11-23, opportunity-recon:
        #   OPP-maker   performs execute+plan   wakes execute     140 READY plan tasks
        #   OPP-lead    performs approve+retro  wakes approve     93 READY retro, 28 repair, 5 shape
        # The department's clock was running every fifteen minutes and dispatching into the one stage
        # that had work, which is why the failure read as "nothing to do" rather than as a jam.
        covered = {w[1] for w in live if w[1]}
        if covered:
            for st in sorted(stages):
                if st in covered:
                    continue
                waiting = sum(1 for _i, s in _claimable if s == st)
                if not waiting:
                    continue        # nothing waiting there is not this rule's business
                add("error", "schedule.nowake",
                    f"employee {emp[0]} ({emp[1]}) performs '{st}' but no enabled wake schedule "
                    f"wakes it into that stage (wakes: {', '.join(sorted(covered)) or 'unstaged'}); "
                    f"{waiting} ready '{st}' task(s) are waiting for a body that is never dispatched "
                    "there. Add one with `holon schedule add --as <employee> --kind wake "
                    '--cron "*/15 * * * *" --stage <stage>`, or narrow its roles')
    if _any_clock and _employees and len(_unwoken) == len(_employees):
        add("error", "schedule.nowake",
            f"{len(_unwoken)} active employee(s) and no employee has a live wake schedule: no "
            f"clock can wake any of them, so nothing schedules work into this organization "
            f"(the kernel still claims ready stages by hand: `holon dispatch --as <id> "
            f"--stage <stage>`). Fix with `holon schedule add --as <id> --kind wake --cron "
            f"\"*/15 * * * *\" --stage <stage>` per employee, where <stage> is one each "
            f"performs")
    else:
        for emp, roles, stages, wakes in _unwoken:
            # reaches here only because SOME employee is woken, so the instance has a live
            # path: this body's finding is local and must name a schedule. A body with no
            # schedule at all in this branch is NOT reported -- the kernel claims ready
            # stages itself, so a clock-less body is not by itself unfireable, and crying
            # wolf on it is exactly the failure mode the ledger records most often.
            if not wakes:
                continue
            dead = wakes[0]
            # SAY WHETHER ANOTHER KIND OF CLOCK ALREADY FIRES FOR THIS BODY, OR THE READER IS SENT
            # TO THE WRONG HALF. This rule counts `kind='wake'` schedules only, so a body whose
            # Chair replaced a wake with a RECURRING schedule is reported as having a disabled wake
            # -- naming a row the Chair deliberately retired. MEASURED 2026-11-24: `LoO
            # Conversational`'s wake was enabled at 00:52 and disabled at 00:55, and at 01:05 the
            # Chair created a recurring hourly schedule for the same body; the rule has reported
            # "its wake schedule ... is disabled" ever since, while the recurring one fires hourly
            # and dispatches nothing. The FINDING is right -- the body is idle -- and the REASON was
            # wrong, which is the failure this file's own comment names as worse than no reason.
            _other = q("SELECT id, kind, enabled FROM schedules WHERE employee_id=? "
                       "AND kind <> 'wake' AND enabled=1", emp[0])
            _other_note = (
                f"; an enabled {', '.join(sorted({o[1] for o in _other}))} schedule "
                f"({', '.join(o[0] for o in _other)}) fires for this body instead, so the fix is not "
                "`schedule enable` -- read what that schedule's work does"
                if _other else "")
            # DISABLED FIRST. Measured 2026-11-12 on the live instance: three employees' wake
            # schedules were disabled and named a stage their roles still perform, and the
            # finding told the reader the stage was wrong — so the fix it named (change the
            # stage) was beside the point, and the one command that worked (`schedule enable`)
            # was not the one it offered. A wrong reason is worse than no reason: it sends the
            # reader to the wrong half of the code. The stage-mismatch arm is reached only when
            # the schedule is ENABLED and its stage has drifted from the employee's roles.
            why = (f"its wake schedule {dead[0]} is disabled" if not dead[3] else
                   f"its wake schedule {dead[0]} names the {dead[1]} stage, which its current "
                   f"roles ({', '.join(roles) or 'none'}) no longer perform" if dead[1] else
                   f"its wake schedule {dead[0]} is disabled")
            # AND THE "FIX" MUST NOT CONTRADICT THE REASON JUST GIVEN. When another kind of
            # clock already fires for this body, offering `schedule enable <the disabled row>`
            # tells the reader to re-light a schedule the Chair deliberately retired -- which is
            # how the original message read for eleven hours while the recurring one fired.
            _fix = ("" if _other else
                    f" (fix: `holon schedule enable {dead[0]}` -- named with `--force`, which it "
                    f"takes only if the lane is unstaffed -- or "
                    f"`holon schedule add --as {emp[0]} "
                    '--kind wake --cron "*/15 * * * *" --stage <stage>`, where <stage> is '
                    f"one it performs: {', '.join(sorted(stages)) or 'none'})")
            add("error", "schedule.nowake",
                f"employee {emp[0]} ({emp[1]}, {', '.join(roles) or 'no roles'}) cannot be "
                f"dispatched by its clock: {why}: the schedule cannot wake it{_other_note}{_fix}")

    _mark("wakes")
    # A3 (2026-10-22 audit): a result's `artifacts` are the permanent record of what it left
    # behind, and until now nothing re-read them — two of six live pointers had already stopped
    # resolving, rotted in `outputs` where only a verifier's glance ever saw them. Re-resolve
    # every execute output's artifacts; a path that no longer exists is a warning naming the
    # work and the pointer. A relative artifact is resolved against its work's workdir (the
    # contract's rule: workdir-relative), never against this process's cwd.
    for r in q("SELECT w.id AS work_id, w.title, w.workdir, o.body FROM outputs o "
               "JOIN tasks ex ON ex.id = o.task_id JOIN tasks w ON w.id = ex.parent_id "
               "WHERE o.kind='execute' AND o.body LIKE '%artifacts%' AND o.superseded=0"):
        try:
            arts = (json.loads(r["body"]) or {}).get("artifacts") or []
        except (json.JSONDecodeError, TypeError):
            continue
        for a in arts:
            if not isinstance(a, str) or not a.strip() or "://" in a:
                continue
            p = Path(a).expanduser()
            if not p.is_absolute() and (r["workdir"] or "").strip():
                p = Path(r["workdir"]).expanduser() / p
            if not p.exists():
                add("warning", "artifacts.dangling",
                    f"{r['title']} ({r['work_id']}) names artifact {a!r}, which does not exist — the "
                    "organization's record points at something it can no longer reach (restore it, or "
                    "supersede the result)")

    # A4 (2026-10-22 audit): placement was fenced nowhere, and a directory grew at the
    # instance root because a body put it there (five tasks' workdir on a live instance,
    # named by no config and no kernel vocabulary). A root directory is legitimate when the
    # kernel owns it (its own vocabulary), when a work names it as its workdir, or when a
    # declared [scope] root covers it; anything else is a stray, and the fix is to declare
    # it or remove it — never to let it keep growing unnamed.
    # `.git` is in the vocabulary because `install.py` creates it: a cold-installed instance
    # versions its own declared surface (scripts/instance-autocommit.sh), so the repository is a
    # structural part of an instance rather than a stray directory. Without this row every
    # instance with a repo carried a permanent `scope.stray` warning for a directory the kernel
    # itself made.
    _vocab = {"config", "execution", "capabilities", "bylaws", "skills", "kb", "genome",
              "adapters", "backups", "ventures", "governance", ".clock", "ad", "isolation", ".git"}
    # A work's workdir may sit *inside* a root directory no work names directly — the recurring
    # plans point at `<root>/operations/<plan>`, and `operations/` is declared by that use. So every
    # ancestor from the workdir up to the instance root is declared, not only the leaf.
    used = set()
    for r in q("SELECT workdir FROM tasks WHERE workdir IS NOT NULL AND workdir<>''"):
        p = Path(r[0]).expanduser().resolve()
        if p.is_relative_to(k.home.root.resolve()):
            used.update(p.relative_to(k.home.root.resolve()).parts)

    covered = [Path(x).expanduser().resolve() for group in (k.config.get("scope", {}).get("roots") or [],
               *(d.get("roots") or [] for d in (k.config.get("scope", {}).get("dept") or {}).values()))
               for x in group]
    # `[scope] readonly` is the third declaration surface: directories the operator names as
    # instance-owned but grants NO agent reach — archive/, state/, supervisor/ and their
    # kin. Doctor counts them as declared (no `scope.stray`), and deliberately nothing else
    # reads the key: it is a statement about placement, not a permission.
    covered += [Path(x).expanduser().resolve()
                for x in (k.config.get("scope", {}).get("readonly") or [])]
    # AND WHAT THE RUNNER WAS ACTUALLY GRANTED, WHICH IS A SECOND AND EQUAL DECLARATION. The read
    # above consults `[scope]` only, and on the live instance that table is EMPTY -- 0 roots -- while
    # the isolation plan grants 30+ instance subpaths, `venv/` and `scripts/` among them. So the
    # check reported the instance's own virtualenv and its own scripts directory as "sits at the
    # instance root named by nothing", which is false: `holon.toml` line 503 names the venv in
    # `[scope].reads` and a smoke check runs the instance venv's python by absolute path.
    #
    # The remedy it named -- "declare it (a [scope] root, or a work's workdir) or remove it" -- would
    # have the operator DELETE a working virtualenv to silence a warning about a declaration the
    # operator had already made in the other place. That is the round-146 shape (a wrong reason is
    # worse than none) with a destructive fix attached, so both declaration surfaces are read.
    try:
        from holon.execution import isolation as _iso
        _plan = _iso.setup_plan(k)
        for _k2 in ("reads", "writes"):
            for _x in (_plan.get(_k2) or []):
                if isinstance(_x, str):
                    covered.append(Path(_x).expanduser().resolve())
    except Exception:                                   # pragma: no cover - defensive
        pass
    if k.home.root.is_dir():
        for d in sorted(k.home.root.iterdir()):
            if not d.is_dir() or d.name in _vocab or d.name in used:
                continue
            if any(d.resolve().is_relative_to(c) or c.is_relative_to(d.resolve()) for c in covered):
                continue
            add("warning", "scope.stray",
                f"{d.name}/ sits at the instance root named by nothing: no work's workdir, no [scope] "
                "root, no kernel vocabulary. Declare it (a [scope] root, or a work's workdir) or "
                "remove it — an undeclared directory is where placement discipline goes to die")

    # The FILE half of scope.stray. `paths.py` derives every path from HOLON_HOME: work.db is
    # `execution/runtime/work.db`, memory.db is `capabilities/memory/memory.db`, and nothing the
    # kernel opens lives at the instance root. A `*.db` (and its -wal/-shm sidecars) sitting at
    # the root is therefore an undeclared database -- measured live 2026-11-23, an empty 8 KB
    # `work.db` beside the real 41 MB one, left by a probe that built a Kernel at the wrong home.
    # The cost is quiet: a tool or a reader that globs for `work.db` can open the empty one, and
    # the layout rule that keeps an instance legible ("every path derives from HOLON_HOME") is
    # broken with no signal. A stray directory is fenced above; this is the same rule for files.
    if k.home.root.is_dir():
        for f in sorted(k.home.root.iterdir()):
            if not f.is_file():
                continue
            name = f.name
            if name.endswith((".db", ".db-wal", ".db-shm")):
                add("warning", "stray.db",
                    f"{name} sits at the instance root: no kernel path opens a database there "
                    "(work.db is execution/runtime/work.db, memory.db is capabilities/memory/"
                    "memory.db). Remove it — a second database at the root is where a reader opens "
                    "the wrong file and the one-path-per-database rule stops holding")

    _mark("placement")
    # separation of duties, in history
    for r in q("SELECT a.id, a.decided_by FROM tasks a JOIN task_needs n ON n.task_id=a.id JOIN outputs o "
               "ON o.task_id=n.needs_id WHERE a.stage='approve' AND a.decided_by IS NOT NULL"):
        author = json.loads(w.execute("SELECT body FROM outputs WHERE task_id=(SELECT needs_id FROM task_needs "
                                      "WHERE task_id=?)", (r[0],)).fetchone()[0]).get("author")
        if author and r[1] == f"emp:{author}":
            add("error", "separation.approve", f"{r[0]}: {r[1]} approved their own plan")
    for r in q("SELECT o.task_id, o.verified_by, u.employee_id FROM outputs o JOIN runs u ON u.id=o.run_id "
               "WHERE o.kind='execute' AND o.verified_by = 'emp:' || u.employee_id"):
        add("error", "separation.verify", f"{r[0]}: {r[1]} verified their own work")
    for r in q("SELECT approver, task_class, max_grade FROM authority WHERE max_grade NOT BETWEEN -1 AND 4"):
        add("error", "authority.range", f"{r[0]} on {r[1]}: G{r[2]}")

    _mark("sod")
    # budgets
    for d in k.org.depts():
        if d["id"] in k.over_budget():
            waiting = w.execute("SELECT count(*) FROM tasks WHERE dept_id=? AND stage IS NOT NULL AND status='ready'",
                                (d["id"],)).fetchone()[0]
            if waiting:
                cap = k.budget(d["slug"])
                use = k.budget_usage(d["id"])
                attempts = cap.get("max_runs_per_dept_per_day") or 0
                results = cap.get("max_results_per_dept_per_day") or attempts
                # NAME THE CEILING THAT REFUSED. "At its budget cap" leaves the reader to guess
                # which of the three, and the wrong guess is a change that does not help.
                if results and use["results_last_24h"] >= results:
                    which = f"its result ceiling ({use['results_last_24h']} of {results} results delivered)"
                elif attempts and use["runs_last_24h"] >= attempts:
                    which = f"its attempt ceiling ({use['runs_last_24h']} of {attempts} runs started)"
                else:
                    which = f"its concurrency ceiling ({use['running']} of {cap.get('max_running_per_dept')} running)"
                add("warning", "budget.cap", f"{d['slug']} is at {which} with {waiting} ready stages waiting")

    # THE RESULTS CEILING CAN BE ADVISORY, AND THEN SOMETHING MUST STILL SAY SO. `over_budget`
    # leaves it out when `[budget] results_cap_blocks` is false, which is the point -- a department
    # that delivered its allowance has succeeded and must keep working. But taking it out of the
    # blocking set must not take it out of the operator's view: the number is exactly the thing
    # worth seeing, because it says the department is producing and the queue behind it is growing.
    # Reported only in the advisory case; when the ceiling blocks, the loop above already says so.
    for d in k.org.depts():
        cap = k.budget(d["slug"])
        if cap.get("results_cap_blocks", True):
            continue
        results = cap.get("max_results_per_dept_per_day") or 0
        if not results:
            continue
        use = k.budget_usage(d["id"])
        if use["results_last_24h"] < results:
            continue
        waiting = w.execute("SELECT count(*) FROM tasks WHERE dept_id=? AND stage IS NOT NULL AND status='ready'",
                            (d["id"],)).fetchone()[0]
        if waiting:
            add("warning", "budget.results_advisory",
                f"{d['slug']} has delivered its result allowance ({use['results_last_24h']} of {results}) "
                f"and is still working — `results_cap_blocks` is false, so this is a report and not a "
                f"refusal — with {waiting} ready stages waiting")

    _mark("budgets")
    # leases
    n = w.execute("SELECT count(*) FROM runs WHERE status='running' AND lease_until < ?", (now(),)).fetchone()[0]
    if n:
        add("warning", "runs.expired", f"{n} runs past their lease: the heartbeat (`holon tick`) is not running")

    # the heartbeat's liveness stamp (G3): the clock organ (the gateway, or the kernel's
    # own timer) runs `holon tick` every 2 minutes and stamps .clock/last_tick with the unix
    # seconds of the last successful tick. Three cadences without a word (6+ minutes) means
    # the heartbeat is dead — schedules stop firing, leases stop renewing, held results are
    # never handed in — and nothing else says so. An absent stamp on a young instance stays
    # silent (no tick has run yet); a stale one is the warning, and a fresh one silences it.
    # The rule is `heartbeat_age_minutes` above, shared with the out-of-tick `holon watchdog`.
    hb_state, hb_age = heartbeat_age_minutes(k)
    if hb_state in ("stale", "unreadable"):
        # An ERROR, not a warning, and the reason is measured: the one thing that
        # would have surfaced a dead heartbeat was `triggers()`, which runs INSIDE the
        # tick that stopped, and `_doctor` opens an incident only for `severity ==
        # "error"` -- so the instrument that named a dead clock was the clock, and the
        # 2026-10-31 live instance cost 568 minutes of silence before anyone looked.
        # Escalating it means any path that runs doctor without the heartbeat (a
        # person, the broker, the dashboard) reaches the Chair. A healthy clock is
        # silent by the same read, so this is not an alarm -- and the out-of-tick
        # `holon watchdog` now opens that incident even when the clock is what stopped.
        if hb_state == "unreadable":
            add("error", "heartbeat.stale",
                "the heartbeat's completed-tick stamp (.clock/tick_state.json) is unreadable: it should "
                "hold the unix seconds of the last tick that finished its sweep")
        else:
            add("error", "heartbeat.stale",
                f"the heartbeat's last COMPLETED tick is {int(hb_age)} minutes old (.clock/tick_state.json "
                "completed_ok_at): the clock (`holon tick` every 2 minutes — the systemd timer or the "
                "gateway's clock organ) has stopped or every tick is dying mid-sweep, so due operations "
                "never fire and expired leases never renew (restart it, and see the tick's errors in the "
                "journal / the gateway's log; `heartbeat.tick` names a tick that fails every pass)")

    # THE TICK THAT STARTS BUT NEVER COMPLETES (observability phase 1). `heartbeat.stale` reads the
    # completion stamp; this reads the whole record: a `started` that keeps advancing while
    # `completed_ok` freezes is a tick dying mid-sweep every pass — the `9cf1682` half-dead shape —
    # and a persisted `error` names what killed it. A tick legitimately in flight is silent unless
    # it has been running past the stale window itself.
    try:
        from holon.execution import tick_state as _tick_state
        _ts = _tick_state.read(k.home)
        _started, _completed = _ts.get("started_at"), _ts.get("completed_ok_at")
        _err = _ts.get("error")
        if _err and _started and (_completed is None or _started > _completed):
            add("error", "heartbeat.tick",
                f"the last tick failed before completing: {_err} — `started` keeps advancing while "
                "`completed_ok` stays frozen, so schedules, leases and dispatches are not running "
                "even though the daemon looks alive")
        elif (_started and _completed is not None and _started > _completed
              and (time.time() - float(_started)) > HEARTBEAT_STALE_MIN * 60):
            add("warning", "heartbeat.tick",
                f"a tick has been running for {int(time.time() - float(_started))}s without "
                "completing: either a very long sweep or a wedge the lock TTL has not reached yet")
    except Exception:
        pass   # the tick record is telemetry; it must never silence the rest of doctor

    # TELEMETRY WRITES THAT FAILED SILENTLY (hardening wave A). `runtime_log.emit` /
    # `write_state` / `append` swallow their own errors by contract — a log that cannot
    # be written must not be the reason the work fails — but "swallowed" used to mean
    # "invisible": a full disk or a bad mount stopped every runtime record with no
    # signal. The writers now count each failure into `log_errors.json`, which
    # `saturation()` surfaces; a nonzero total means observability itself is degraded.
    try:
        from holon.execution import runtime_log as _rtlog
        _le = _rtlog.error_counts(k.home)
        if _le.get("total"):
            add("warning", "runtime.log_errors",
                f"{_le.get('total')} telemetry write(s) failed and were swallowed "
                f"(by kind: { {k2: v for k2, v in _le.items() if k2 not in ('total', 'last_ts')} })"
                f" — runtime.jsonl / state.json / dispatch.log may have gaps; last at "
                f"{_le.get('last_ts')}")
    except Exception:
        pass   # the counter file is telemetry; it must never silence the rest of doctor

    # THE NOTIFICATION BLACKOUT SENSORS (observability phase 1). `notify_seq` advancing only on a
    # successful send is correct — but nothing watched it, so a command that fails every send (or
    # items that pile up while the cadence holds) went weeks unnoticed. Two readings, both off
    # `[notify]` config: `notify.lag` fires when pending items have waited past `max_silence_h`
    # or the seq cursor trails `max(events.seq)` by `seq_lag_events`; `notify.failing` fires on
    # `failing_streak` consecutive failed sends. An instance with no `[notify] command` is silent
    # by contract — there is no channel to black out.
    if (k.config.get("notify") or {}).get("command"):
        ncfg = k.config.get("notify") or {}
        try:
            nseq = int(k._setting("notify_seq") or 0)
            ntop = w.execute("SELECT coalesce(max(seq), 0) FROM events").fetchone()[0]
            last_sent = w.execute(
                "SELECT max(ts) FROM events WHERE entity='notify' AND to_status='sent'").fetchone()[0]
            pending = k.pending_for_chair(nseq)
            max_silence_h = float(ncfg.get("max_silence_h", 26) or 0)
            silence_h = None
            if last_sent:
                try:
                    silence_h = (datetime.now(timezone.utc)
                                 - datetime.fromisoformat(str(last_sent).replace("Z", "+00:00"))
                                 ).total_seconds() / 3600
                except ValueError:
                    silence_h = None
            lag = int(ntop) - nseq
            max_lag = int(ncfg.get("seq_lag_events", 20000) or 0)
            if pending and max_silence_h and (silence_h is None or silence_h > max_silence_h):
                add("warning", "notify.lag",
                    f"{len(pending)} item(s) wait for the Chair and the last successful notify was "
                    f"{('never' if silence_h is None else f'{silence_h:.1f}h ago')} (threshold "
                    f"{max_silence_h}h): the notification channel may be blacked out "
                    f"(notify_seq {nseq} of events.seq {ntop}, lag {lag})")
            elif max_lag and lag > max_lag:
                add("warning", "notify.lag",
                    f"notify_seq {nseq} trails events.seq {ntop} by {lag} events (threshold "
                    f"{max_lag}): sends are being held or failing — see notify.failing")
            streak = int(ncfg.get("failing_streak", 3) or 0)
            if streak:
                rows = w.execute(
                    "SELECT to_status FROM events WHERE entity='notify' ORDER BY seq DESC LIMIT ?",
                    (streak,)).fetchall()
                if len(rows) == streak and all(r["to_status"] == "failed" for r in rows):
                    last = w.execute(
                        "SELECT note FROM events WHERE entity='notify' AND to_status='failed'"
                        " ORDER BY seq DESC LIMIT 1").fetchone()
                    add("error", "notify.failing",
                        f"the last {streak} notify sends all failed"
                        + (f" — last error: {(last['note'] or '')[:200]}" if last else "")
                        + ": the Chair is not being reached; fix `[notify] command` or the channel")
        except Exception as e:
            add("warning", "notify.unreadable", f"the notification cursor could not be checked: {e}")

    _mark("heartbeat")
    # the audit trail (G2, 2026-10-30: the shared walker, not a second copy of its loop)
    from holon.core.db import walk_chain
    chain = walk_chain(k.wconn)
    if chain["breaks"]:
        b = chain["breaks"][0]
        more = ("" if chain["break_count"] == 1 else
                f" — and {chain['break_count'] - 1} more break(s) after it, named by `holon audit walk`")
        # An attestation does not repair the chain, and the finding must not read as if one did.
        # But an operator who has already signed `holon audit attest` must be told that the error
        # they are reading is the one they accepted, rather than left to wonder whether their act
        # landed: the remedy that changes nothing is the 2026-10-26 advice class.
        attested = [a for a in chain["attestations"] if a["break_seq"] == b["seq"]]
        if attested:
            more += ("; the Chair attested this break on "
                     + ", ".join(f"event {a['seq']}" for a in attested)
                     + " — the chain is not healed, and the rows after the break are accepted")
        # AN ATTESTED BREAK IS A WARNING, NOT AN ERROR. The check reported `error` either way, and
        # the remedy — `holon audit attest` — had already been applied to THIS very break
        # (event 3584). So the error fired on every doctor run forever, on a condition whose only
        # remedy the operator had already taken, which is the round-26 "remedy that changes
        # nothing" class one layer up: the message even said "the Chair attested this break" in
        # the same sentence as the error. Measured live 2026-11-27: this single check was 1 of 32
        # errors and its own text told the reader it was already handled.
        #
        # What stays an error is an UNATTESTED break, because that one needs an act. An attested
        # one is a standing fact about the trail's history — it should be visible, and it must not
        # outrank every real error in the count.
        add("warning" if attested else "error", "audit.chain",
            f"event {b['seq']} breaks the hash chain ({b['reason']}: edited, "
            f"deleted, or inserted){more}"
            + ("; ATTESTED — the standing fact is recorded, so this is a warning and not a "
               "to-do" if attested else "; NO ATTESTATION — the Chair has not signed this break"))

    # K-1: AN APPLIED MIGRATION THE SHIPPED FILE NO LONGER MATCHES. The live 2026-11-23 outage was
    # exactly this -- `automation_gates` 0037 applied with one CHECK, the file shipped another -- and
    # it crashed `holon tick` for two days while doctor reported the schema clean, because the only
    # checksum comparison lived in `holon lint`, which cannot see $HOLON_HOME. Doctor runs the SAME
    # rule (db.edited_applied_migrations, called by lint too) against the live databases, so a fresh
    # install that hits this class fails loud here instead of silently crash-looping the heartbeat.
    from holon.core.db import edited_applied_migrations
    for db_name, conn in (("work", k.wconn), ("memory", k.mconn)):
        try:
            for name, _sum in edited_applied_migrations(conn, db_name):
                add("error", "schema.migration",
                    f"{db_name}/{name} was edited after it was applied: the live database's CHECK/schema "
                    f"no longer matches the shipped migration, so code that writes the new shape crashes "
                    f"on the old constraint. Restore the file (`git checkout -- "
                    f"holon/migrations/{db_name}/{name}`) or mint a new migration that repairs the live "
                    f"table -- do not edit an applied migration (law 6)")
        except Exception:
            pass

    # K-3: THE INSTANCE HOME IS NOT A KERNEL CHECKOUT. A dev checkout run with HOLON_HOME pointing at
    # itself writes venv/, tests/, docs/, scripts/, research/ and a second empty work.db at the
    # instance root (measured live 2026-11-23: nine stray directories plus a stray 8 KB work.db). The
    # structural rule lives in paths.looks_like_kernel_checkout (package + migrations + a packaging
    # file), which is precise enough not to fire on a legitimate instance that merely is its own git
    # repo. `scope.stray` names the spill afterwards; this names the cause once, so the next operator
    # fixes the home rather than sweeping the symptoms.
    from holon.core.paths import looks_like_kernel_checkout
    if looks_like_kernel_checkout(k.home.root):
        add("error", "security.home",
            "HOLON_HOME points at a kernel SOURCE checkout (it carries holon/migrations/ and a "
            "packaging file): an instance home does not. Running the kernel with its own checkout "
            "as the home writes venv/, tests/, docs/ and a stray work.db at the instance root. Set "
            "HOLON_HOME to a dedicated instance directory and run the tests from the checkout.")

    _mark("audit_migrations")
    # security
    if not k.auth.configured:
        add("error", "security.auth", "no Chair key: the CLI runs in open mode (anyone acts as the Chair); "
                                      "run `holon init`")
    else:
        path = k.auth.chair_key_path()
        if path.exists() and stat.S_IMODE(path.stat().st_mode) & 0o077:
            add("error", "security.chair_key", f"{path} is readable by others (chmod 600)")
        # THE MODE IS HALF THE INVARIANT, AND THE ACL IS THE HALF THAT RE-GRANTS IT. Measured live
        # 2026-11-23: the key dir was 0770 with a DEFAULT ACL granting the agent user rwx, so every
        # key in it -- 455 of them, the live Chair key included -- was 0670 with a named entry for the
        # agent. `chmod 600` alone fixes the file and lasts exactly until the next key is minted,
        # because the default ACL governs what a new file INHERITS. `holon/integrity/keys.py` has
        # documented the invariant ("the key dir is 0700 and each file 0600") since it was written and
        # nothing enforced it; `holon keys secure` now does.
        #
        # A named entry for the AGENT USER is the dangerous shape here: it is not "readable by others"
        # in the mode sense, it is a named grant to the one principal that must never hold the Chair's
        # credential -- an agent that can read it can act as the Chair.
        try:
            _kd = path.parent
            if _kd.exists():
                if stat.S_IMODE(_kd.stat().st_mode) & 0o077:
                    add("error", "security.key_dir",
                        f"{_kd} is {oct(stat.S_IMODE(_kd.stat().st_mode))}; the key dir must be 0700 "
                        f"(`holon keys secure --apply`)")
                _owner_name = _kd.stat().st_uid
                import pwd as _pwd
                try:
                    _owner_name = _pwd.getpwuid(_owner_name).pw_name
                except KeyError:
                    _owner_name = str(_owner_name)
                _acl = subprocess.run(["getfacl", "-p", str(_kd)], capture_output=True, text=True)
                _bad = [ln.strip() for ln in (_acl.stdout or "").splitlines()
                        if ln.startswith("default:user:") and ln.split(":")[1] not in ("", "root")
                        and ln.strip().split(":")[1] != _owner_name]
                if _bad:
                    add("error", "security.key_dir",
                        f"{_kd} carries a DEFAULT ACL for another user ({'; '.join(_bad)}), so every "
                        f"key minted from now on is readable by them -- a chmod fixes today's file "
                        f"and not tomorrow's (`holon keys secure --apply`)")
                _loose = 0
                for _f in _kd.rglob("*"):
                    if _f.is_file() and stat.S_IMODE(_f.stat().st_mode) & 0o077:
                        _loose += 1
                if _loose:
                    add("error", "security.chair_key",
                        f"{_loose} key file(s) under {_kd} are readable by group or other "
                        f"(chmod 600; `holon keys secure --apply` fixes the dir, its defaults and "
                        f"every key)")
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            path.relative_to(k.home.root)
            add("error", "security.chair_key", "the Chair key lives inside the instance, where agents may read it")
        except ValueError:
            pass
    mode = stat.S_IMODE(k.home.root.stat().st_mode)
    if mode & 0o002:
        add("error", "security.home", f"{k.home.root} is world-writable")
    try:
        autonomy.policy(k.config)
    except ValueError as e:
        add("error", "config.autonomy", str(e))
    from holon.execution import drivers
    try:
        for d in drivers.available(k.home).values():
            if d.scope_fingerprint and d.scope_fingerprint != k.scope_fingerprint():
                add("error", "scope.drift", f"driver {d.name} was installed for another [scope] "
                                            f"({d.scope_fingerprint} ≠ {k.scope_fingerprint()}): re-run its installer")
    except drivers.DriverError as e:
        add("error", "drivers", str(e))
    if k.config.get("classes"):
        for r in w.execute("SELECT t.id, t.task_class, d.slug FROM tasks t LEFT JOIN departments d ON d.id=t.dept_id "
                           "WHERE t.stage IS NULL AND t.task_class IS NOT NULL AND t.status NOT IN "
                           "('done','failed','cancelled')").fetchall():
            if k.classes_for(r["slug"]) and r["task_class"] not in k.classes_for(r["slug"]):
                add("warning", "classes.unknown", f"{r['id']} has task class {r['task_class']!r}, outside "
                                                  f"{r['slug'] or 'the organization'}'s taxonomy")
    stale = k.stale_skill_exports()

    if stale:
        add("warning", "skills.export_stale", f"{len(stale)} exported skill files differ from the library "
                                              f"(e.g. {stale[0]}): `holon skill export` again, or let a skill change land")
    if k.config["planner"].get("trust_harness_read_only"):
        add("warning", "config.read_only", "[planner] trust_harness_read_only = true: the kernel's read-only "
                                           "guard is skipped for harnesses that claim to enforce it")
    _mark("security")
    # Wave B anti-entropy sensor (`holon/integrity/entropy.py`): structural drift the lint
    # rules cannot see — modules past `[anti_entropy] max_module_loc`, cross-department raw
    # imports bypassing `sub-systems/` links, near-duplicate forks across departments.
    # Read-only; `cap_repeats` bounds the report like every other check.
    try:
        from holon.integrity import entropy as _entropy
        for f in _entropy.scan(k):
            add(f.get("severity", "warning"), f["rule"], f["message"], where=f.get("where"))
    except Exception as e:      # a sensor that cannot read must not silence the rest
        add("warning", "entropy.structural",
            f"the anti-entropy scan could not run: {type(e).__name__}: {e}")
    _mark("entropy")
    k._doctor_check_ms = {n: round(v, 1) for n, v in checks_ms.items()}
    return cap_repeats(out)


PER_CHECK_CAP = 10


def cap_repeats(findings: list[dict]) -> list[dict]:
    """At most `PER_CHECK_CAP` findings per check, then one line saying how many were folded.

    A report whose size tracks HISTORY rather than FINDINGS is a report nobody reads. Measured on the
    live instance (2026-11-14): 1,334 lines and 329,769 bytes carrying **53 distinct messages** --
    `incident.guard` alone emitted 1,274, one per closed incident that left no guard and no waiver,
    because that check walks every such incident in the table. The heartbeat runs `holon doctor`
    every `[healing] doctor_every_min`, so the report grew with the instance's age.

    `_doctor` already caps what goes into an incident's body at ten messages per check; the CLI capped
    nothing, so the surface a person and an agent actually read was the uncapped one. Capping here
    fixes every consumer at once -- the CLI, MCP, and the heartbeat -- rather than each of them
    remembering to.

    The fold line keeps the count and names the remedy's surface, because "1,274 problems" with no
    next step is the noise this replaces.
    """
    counts: dict[str, int] = {}
    for f in findings:
        counts[f["check"]] = counts.get(f["check"], 0) + 1
    out: list[dict] = []
    seen: dict[str, int] = {}
    for f in findings:
        check = f["check"]
        seen[check] = seen.get(check, 0) + 1
        if seen[check] > PER_CHECK_CAP:
            continue
        if seen[check] == PER_CHECK_CAP and counts[check] > PER_CHECK_CAP:
            f = {**f, "message": f"{f['message']}\n({counts[check] - PER_CHECK_CAP} more of this check are not "
                                 f"shown: {check} is reported {counts[check]} times in total)"}
        out.append(f)
    return out


def _smoke_paths_outside_reach(k) -> list[str]:
    """Absolute paths a CRITICAL smoke check names that lie outside the plan's declared reach.

    Returns `"dept/check: /path"` strings, deduplicated by path, because the reader needs to know
    WHICH check is unreachable and WHERE it points -- a count alone sends them hunting.

    THE FIRST VERSION OF THIS READ THE WRONG VARIABLE. It built `(slug, name, cmd)` rows, then in
    the reporting loop asked `c.get("critical")` where `c` was the loop variable left over from
    BUILDING the rows -- so `critical` was read from whichever check happened to be last, not from
    the row being examined. It returned 0 paths on an instance where two critical checks provably
    name unreachable paths. A filter that reads a stale binding is worse than no filter: it answers
    the question with a number that looks measured. The flag now travels IN the row.
    """
    import re as _re
    from pathlib import Path as _Path
    from holon.execution import isolation
    try:
        plan = isolation.setup_plan(k)
    except Exception:
        return []
    reach = {str(r) for r in (plan.get("reads") or []) if isinstance(r, str)} | \
            {str(r) for r in (plan.get("writes") or []) if isinstance(r, str)}
    if not reach:
        return []
    sm = k.config.get("smoke", {}) or {}
    # (slug, name, cmd, critical) -- the flag travels with its row
    rows: list[tuple[str | None, str, str, bool]] = []
    for c in sm.get("checks") or []:
        rows.append((None, c.get("name") or "?", c.get("cmd") or "", bool(c.get("critical"))))
    for slug, d in (sm.get("dept") or {}).items():
        for c in d.get("checks") or []:
            rows.append((slug, c.get("name") or "?", c.get("cmd") or "", bool(c.get("critical"))))
    out: list[str] = []
    seen: set[str] = set()
    for slug, name, cmd, crit in rows:
        if not crit:
            continue
        for raw in _re.findall(r"(/[\w./~-]+)", cmd or ""):
            pp = _Path(raw).expanduser()
            try:
                if not pp.exists():
                    continue
            except OSError:
                continue
            if any(str(pp) == c or str(pp).startswith(c.rstrip("/") + "/") for c in reach):
                continue
            if str(pp) in seen:
                continue
            seen.add(str(pp))
            out.append(f"{(slug or '(global)')}/{name}: {pp}")
    return out

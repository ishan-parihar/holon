"""Kernel library: the module-level half of `service.py`.

Everything the `Kernel` class shares with its callers that is not a method: the operation/command
resolvers, the write-snapshot helpers, the config model (`DEFAULT_CONFIG`, `CONFIG_KEYS`,
`load_config`), the objective briefs, and `KernelRules`/`Claimed`/`SkillExportError`. Split out of
`service.py` (F6) so the god class is not also the module every import lands in; `service.py`
re-exports every name here, so `from holon.execution.service import X` keeps working.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import tomllib
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from holon.execution.service import Kernel

# `del` keeps the typing-only name off the module surface: test_kernel_split asserts every
# public name kernel_lib defines is reachable on service, and service never had TYPE_CHECKING.
del TYPE_CHECKING

from holon.capabilities import decisions
from holon.capabilities import memory as mem
from holon.capabilities.context import DEFAULT_BUDGET_CHARS
from holon.core import contract, vocab
from holon.core.paths import Home
from holon.core.vocab import BREAKER_BOUNDARIES, CHAIR, STAGES
from holon.execution import bylaws, grading
from holon.execution.work import Rules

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

# A `cd` whose target still names an unexpanded variable leaves the command's cwd UNKNOWN —
# not the kernel's, and not a guess. `_resolves_in` reads this sentinel as "the shell decides"
# for relative paths, the same verdict an unreadable segment already gets.
_CWD_UNKNOWN = object()

_HOME_REF = re.compile(r"\$(?:\{HOLON_HOME\}|HOLON_HOME\b)")


def _home_root(home) -> str | None:
    """The instance root a caller holds — a `Home`, a raw path, or the env fallback.

    `$HOLON_HOME` in an approved command means THIS instance's root at fire time, so the gate
    expands it against the home the kernel/doctor/CLI actually resolved, not against whatever
    the process environment happens to carry.
    """
    if home is None:
        raw = os.environ.get("HOLON_HOME")
    elif hasattr(home, "root"):
        raw = str(home.root)
    else:
        raw = str(home)
    return str(Path(raw).expanduser()) if raw else None


def _expand_cmd_vars(text: str, home_root: str | None) -> str:
    """Expand `$HOLON_HOME`/`${HOLON_HOME}` against the live home, then the rest best-effort.

    What stays unexpanded keeps its `$`, and the resolvers read that as "the shell decides" —
    this gate disables schedules, so an unanswerable path is never a refusal.
    """
    if home_root:
        text = _HOME_REF.sub(lambda _m: home_root, text)
    return os.path.expandvars(text)


def _command_positions(cmd: str, home=None) -> list[tuple[list[str], object]]:
    """(tokens, cwd) per command position, splitting the shell's own separators.

    `cwd` is the directory a `cd` in an earlier segment moved to, because the gate's cwd is not the
    command's: `cd <dir> && python3 tools/x.py` names a script under `<dir>`, and resolving it
    against the kernel's cwd refuses commands whose files exist. It is a string, None (no `cd`
    seen), or `_CWD_UNKNOWN` (a `cd` whose target still holds an unexpanded variable).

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

    QUOTED SEGMENTS ARE PARSED, NOT DROPPED (v2.1.2). The old safety valve skipped any segment
    holding a quote, which silently swallowed `cd "$HOLON_HOME/departments/x"` -- the `cd` never
    moved the cwd, the following `python3 scripts/y.py` resolved against the wrong directory, and
    three live career-pipeline schedules read `schedule.dead` on scripts that exist. `shlex`
    tokenizes the segment the way the firing shell will; a segment it cannot read still drops.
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

    home_root = _home_root(home)
    out, cwd = [], None
    for seg in segments:
        # THE SAFETY VALVES. A redirection, a substitution or a quote `shlex` cannot balance is a
        # shape the tokenizer breaks: `"/path with space/prog"` used to yield `"/path`, and
        # reporting that as missing would disable a schedule whose program is fine. This gate
        # cancels work when it is wrong, so an unreadable segment resolves to "the shell decides".
        if "`" in seg or ">" in seg or "<" in seg:
            continue
        try:
            toks = shlex.split(seg)
        except ValueError:
            continue
        if not toks:
            continue
        # drop `VAR=value` prefixes; the program follows them
        while toks and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", toks[0]):
            toks.pop(0)
        if not toks:
            continue
        toks = [_expand_cmd_vars(t, home_root) for t in toks]
        if toks[0] in ("cd",) and len(toks) > 1:
            nxt = toks[1]
            if nxt.startswith("-"):
                continue
            if "$" in nxt:
                cwd = _CWD_UNKNOWN
                continue
            nxt = str(Path(nxt).expanduser())
            if cwd is _CWD_UNKNOWN and not Path(nxt).is_absolute():
                continue                    # a relative cd under an unreadable cwd stays unknown
            base = Path(cwd) if isinstance(cwd, str) and cwd else Path.cwd()
            cwd = str(base / nxt)
            continue
        if toks[0] in _SHELL_KEYWORDS:
            continue
        out.append((toks, cwd))
    return out


def _resolves_in(toks: list[str], cwd) -> str | None:
    """The token in `toks` that does not resolve, or None. `cwd` is where it would run."""
    prog = toks[0]
    if "$" in prog:
        return None                      # the shell decides
    if "/" in prog:
        target = Path(prog).expanduser()
        if target.is_absolute():
            if not target.exists():
                return prog
        elif cwd is _CWD_UNKNOWN:
            pass                         # relative under an unreadable cd: the shell decides
        else:
            if cwd:
                target = Path(cwd) / target
            if not target.exists():
                return prog
    elif shutil.which(prog) is None:
        return prog
    if len(toks) > 1 and Path(prog).name in _INTERPRETERS and "/" in toks[1]:
        if "$" in toks[1]:
            return None                  # the shell decides
        script = Path(toks[1]).expanduser()
        if script.is_absolute():
            if not script.exists():
                return toks[1]
        elif cwd is _CWD_UNKNOWN:
            pass
        else:
            if cwd:
                script = Path(cwd) / script
            if not script.exists():
                return toks[1]
    return None


def command_resolves(cmd: str, home=None) -> bool:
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

    `home` is the instance the command will fire under: `$HOLON_HOME`/`${HOLON_HOME}` expand
    against it (and quoted `cd` arguments are parsed), so `cd "$HOLON_HOME/dept" && python3
    scripts/x.py` resolves the script under the real department tree instead of reading
    `schedule.dead` on a file that exists. None falls back to the process env.
    """
    return unresolved_command_token(cmd, home) is None


def unresolved_command_token(cmd: str, home=None) -> str | None:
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
    for toks, cwd in _command_positions(cmd, home):
        bad = _resolves_in(toks, cwd)
        if bad:
            return bad
    return None


# ── approved-command content binding (hardening wave A) ────────────────────────
# The approved command is a STRING in the ledger — immutable — but the file it names is not:
# department trees are agent-writable, so bytes approved once could be swapped after the fact
# and an unattended schedule would run unreviewed code forever. `script_file_digests` names the
# files whose CONTENT an approval implicitly covers; the kernel stores their digest at approval
# and re-verifies it every time `run_script` fires.
#
# System prefixes are excluded on purpose: a package upgrade (`/usr/bin/python3` rebuilt) must
# not read as tampering, and the script ARGUMENT beside the interpreter is what carries the
# department's own code anyway. Relative paths are skipped for the same reason
# `command_resolves` is deliberately narrow: the fire-time cwd (a run dir) is not the
# approval-time cwd, so `./tool.sh` cannot be bound honestly — precision over recall, in a
# gate whose failure mode is cancelled work.
_SCRIPT_SYSTEM_PREFIXES = ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/dev",
                           "/proc", "/sys", "/opt", "/snap", "/run", "/boot", "/mnt", "/media")


def _sha256_file(path: Path) -> str | None:
    try:
        h = hashlib.sha256()
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except OSError:
        return None


def _abs(path_str: str) -> Path | None:
    """The absolute path a token names, or None when it is not honestly resolvable."""
    p = Path(path_str).expanduser()
    if not p.is_absolute():
        return None                     # relative: fire-time cwd is not approval-time cwd
    return p


def _is_system_path(p: Path) -> bool:
    s = str(p)
    return any(s == pre or s.startswith(pre + "/") for pre in _SCRIPT_SYSTEM_PREFIXES)


def script_file_digests(cmd: str, home=None) -> dict[str, str]:
    """`{resolved_path: sha256}` for every mutable file `cmd` will execute.

    Two shapes carry department code: an interpreter's script argument
    (`python3 /dept/tool.py`), and a `/`-path program that is not a system binary
    (`/home/.../dept/tool.sh`). Interpreter basenames in the program slot are skipped —
    the script beside them is hashed instead, and a venv's `bin/python` must not bind.
    """
    out: dict[str, str] = {}
    for toks, cwd in _command_positions(cmd or "", home):
        prog = toks[0]
        base = Path(prog).name
        if base in _INTERPRETERS and len(toks) > 1 and "/" in toks[1]:
            p = _abs(toks[1])
            if p is not None and p.is_file():
                digest = _sha256_file(p)
                if digest:
                    out[str(p)] = digest
        if "/" in prog and base not in _INTERPRETERS:
            p = _abs(prog)
            if p is not None and p.is_file() and not _is_system_path(p):
                digest = _sha256_file(p)
                if digest:
                    out[str(p)] = digest
    return out


def script_command_key(cmd: str) -> str:
    """The settings-key suffix binding a command string to its approved file digests.

    Keyed by the COMMAND, not by the work or plan: a recurring firing mints fresh
    plan/approve stage ids for an identical command string, and the binding the Chair
    approved is a property of the command, not of the instance that runs it.
    """
    return hashlib.sha256((cmd or "").strip().encode("utf-8")).hexdigest()[:32]


def script_digests_fingerprint(files: dict[str, str]) -> str:
    """One digest over `{path: sha256}` — the value stored beside the binding."""
    return hashlib.sha256(
        "\n".join(f"{p}:{h}" for p, h in sorted(files.items())).encode("utf-8")
    ).hexdigest()


SCRIPT_WRITE_SCAN_DEPTH = 4
# The paths a command may name without leaving the department's reach: the system's own places.
# The PRICE reads this list (naming /etc is not reaching outside -- every command names it), and
# the WRITE SCAN reads it too (there is nothing to learn by walking /usr/bin). One list, two
# readers: a path the price forgives and the scan hunts would be two rules about one thing.
SCRIPT_IGNORED_PATHS = ("/", "/bin", "/usr", "/usr/bin", "/usr/local", "/usr/local/bin", "/etc",
                        "/dev", "/dev/null", "/proc", "/sys", "/tmp", "/var", "/var/tmp")


def _walk_snapshot(root: Path, out: dict[str, tuple[int, int]], cap: int,
                   max_depth: int, interesting=None, followlinks: bool = True) -> bool:
    """The os.walk half of `_snapshot`: (path -> (mtime_ns, size)) under `root`.

    `interesting(rel)` — when given — keeps only the paths the caller cares
    about (the guardrail wall passes the altitude's denied-surface matcher, so
    a non-git workdir costs the denied tree, not the whole tree). Directories
    are recorded too: a created `checks.toml/` DIRECTORY is itself a denied
    write. (st_dev, st_ino) is the visited set: with followlinks=True two
    spellings of one target collapse to one entry, and with False a bind mount
    or hardlinked ancestor cannot walk forever.
    """
    seen: set[tuple[int, int]] = set()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=followlinks):
        dp = Path(dirpath)
        try:
            st = dp.stat()
            key = (st.st_dev, st.st_ino)
        except OSError:
            dirnames[:] = []
            continue
        if key in seen:
            dirnames[:] = []
            continue
        seen.add(key)
        try:
            rel = dp.relative_to(root).as_posix()
        except ValueError:
            rel = ""
        depth = 0 if rel in ("", ".") else len(Path(rel).parts)
        if depth >= max_depth:
            dirnames[:] = []
        if interesting is not None and dp.name == ".git":
            # `.git` is thousands of objects the globs never name — except
            # `hooks`, the one subtree every non-chair altitude is denied.
            # Descend ONLY there; every other entry is filtered at record time.
            dirnames[:] = [d for d in dirnames if d == "hooks"]
        for name in dirnames + filenames:
            if len(out) >= cap:
                return True
            child = dp / name
            if interesting is not None:
                try:
                    crel = child.relative_to(root).as_posix()
                    if not interesting(crel):
                        continue
                except Exception:
                    pass
            try:
                # `stat`, not `lstat`: a write THROUGH a link changes the TARGET,
                # and the target's timestamp is what says so.
                st = child.stat()
            except OSError:
                continue
            out[str(child)] = (st.st_mtime_ns, st.st_size)
    return False


def _interesting_snapshot(root: Path, interesting, cap: int,
                          max_depth: int) -> dict[str, tuple[int, int]]:
    """Guardrail-mode snapshot: only the paths `interesting` names.

    A git worktree is enumerated by `git ls-files` (tracked + untracked +
    ignored, plus `.git/hooks` — see `policy.worktree_files`), so the stat cost
    is the denied surface, not the tree. Everything else — and any git
    failure — falls back to the bounded walk with the same filter.
    """
    out: dict[str, tuple[int, int]] = {}
    try:
        from holon.execution import policy as _run_policy
        rels = _run_policy.worktree_files(root)
    except Exception:
        rels = None
    if rels is not None:
        for rel in rels:
            if len(out) >= cap:
                break   # the denied surface is small by construction; the cap is the backstop
            rel = rel.lstrip("/")
            try:
                if not interesting(rel):
                    continue
            except Exception:
                pass   # an unanswerable path is kept: fail closed
            p = root / rel
            try:
                st = p.stat()
            except OSError:
                continue
            if not stat.S_ISDIR(st.st_mode):
                out[str(p)] = (st.st_mtime_ns, st.st_size)
                continue
            # A directory git knows as one entry is a gitlink/submodule: the old
            # walk descended into it, so the filtered walk does too.
            _walk_snapshot(p, out, cap, max_depth, interesting=interesting,
                           followlinks=False)
        return out
    _walk_snapshot(root, out, cap, max_depth, interesting=interesting,
                   followlinks=False)
    return out


def _snapshot(roots: list[Path], cap: int | None = None,
              max_depth: int | None = None, interesting=None,
              followlinks: bool = True) -> tuple[dict[str, tuple[int, int]], bool]:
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

    `interesting` switches to guardrail mode: only paths the predicate names are
    recorded, git worktrees take the `git ls-files` fast path, and `followlinks`
    defaults stay the script lane's (it FOLLOWS links on purpose — a write
    through a symlinked dir was measured escaping an unlinked scan). The
    guardrail callers pass followlinks=False: the wall diffs what the run could
    see, and a link's target is not this repo's file.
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
            if interesting is not None:
                out.update(_interesting_snapshot(root, interesting, cap, max_depth))
                continue
            # Symlinked DIRECTORIES are followed. Measured 2026-11-13: `os.walk` does not descend
            # into one by default, so a command that wrote through a link in its workdir wrote
            # where nothing looked -- and a link is the cheapest way to step outside the area the
            # scan covers. The (st_dev, st_ino) visited set keeps a link that points at its own
            # ancestor from walking forever; the entry cap keeps the cost bounded.
            if _walk_snapshot(root, out, cap, max_depth, followlinks=followlinks):
                capped = True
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
                  "rules_enabled": False,
                  # Q6: what a write carrying a credential shape does. "scrub" redacts it to
                  # [REDACTED:<kind>] (the HOLON-MEM v2 G2 contract); "reject" refuses the write
                  # and names the indirection (an env-var NAME via [secrets.dept.<slug>]) to
                  # store instead.
                  "secret_guard": "scrub",
                  # Wave B: one window for every memory log table. Per-table `[retention]
                  # *_days` keys still win; this only fills a slot left at 0 (keep).
                  "log_retention_d": 0},
    # The dream pass (0009). `enabled` is the only key that decides whether the loop runs it at all;
    # `auto_commit` is separate and defaults to False, because a pass that wrote to memory without a
    # reader is exactly the unattended write this whole subsystem exists to avoid.
    "dream": {"enabled": False, "auto_commit": False, "limit": 200, "lease_s": 900},
    "pricing": {"models": {}},
    "healing": {"incident_dept": "", "lease_expiries_for_incident": 2, "schedule_failures_for_incident": 3,
                "run_failures_for_incident": 3, "doctor_every_min": 30,
                # Per-generator mint admission (package item 6, 2026-12-16): a cause may re-mint only
                # after the cooldown, and never more than the per-day cap, however often its incident
                # closes. 0 = off, the file's convention. Instance-sized in holon.toml (read live).
                "incident_mint_cooldown_h": 0, "incident_mints_per_cause_per_day": 0, "backup_every_h": 24, "backup_to": "",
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
                "lint_every_min": 30, "dossier_per_tick": 2,
                # 0.3: how long a daemon auto-restart (a stale broker or telegram unit) is rate-
                # limited to, per check. A restart is a real act on the estate, and a finding that
                # keeps returning must not restart in a loop; 300 s is the floor between two ticks
                # and the ceiling on how often one cause may bounce a service. 0 = no cooldown.
                "restart_cooldown_s": 300,
                # 0.4: how long a held `.tick.lock` may belong to one live holder before the next
                # tick that finds it busy treats the holder as HUNG and opens a `tick.lock_hung`
                # incident. `flock` releases on process death; this is the live-but-wedged case.
                # 900 s is fifteen minutes -- far past a healthy tick, well inside an operator's
                # patience. 0 = never alarm.
                "tick_lock_ttl_s": 900},
    # Work-graph hygiene sweeps. `approval_stale_ttl_h` retires DELEGATED approvals older than
    # the TTL (the approve row is cancelled with a recorded reason; its work goes to
    # needs_input). 0 = off, the file's convention for an unnamed window: expiry is a Chair
    # act (`holon approval expire-stale`) until an operator names a number. Chair-routed
    # approvals are never expired either way.
    "graph": {"approval_stale_ttl_h": 0},
    # Pre-authorized classes (docs/BYLAWS.md §6). `operation_auto_approve` decides, as
    # `policy:operation_auto_approve`, the approval of an operation that is risk=low AND the
    # script lane AND a command the outside-reach witnesses cleared AND judged internal — the
    # class a delegated queue was measured to starve (2026-12-07). False = every operation waits
    # for its approver, which is every instance that never names the key.
    "governance": {"operation_auto_approve": False,
                   # The graduation auditor's admission bar (`graduation.audit`/`scan`):
                   # minimum distinct runs, minimum score, and the reuse-or-recurring rule —
                   # a candidate queues and auto-approves only with `graduate_min_reuse`
                   # departments behind it OR `graduate_recurring_runs` proven runs.
                   # `graduate_min_score` is the auditor's floor; `scan` keeps its own
                   # score>0 shape and lets the auditor be the stricter gate.
                   "graduate_min_runs": 3, "graduate_min_score": 8,
                   "graduate_min_reuse": 2, "graduate_recurring_runs": 50,
                   # Bounded earned demotions: a per-class `demoted:` authority row shadows the
                   # approver's `*` ceiling (`authority_of` reads the class row first), so without
                   # an expiry a demotion bounces every higher-grade plan in that class up to the
                   # CEO/Chair forever. Past this TTL the row is deleted and the wildcard applies
                   # again (`Org.sweep_authority`); the demotion still counts in the track record.
                   # Hours; 0 = off. 168 = one week — long enough to matter, short enough that a
                   # stale shadow cannot hold a department's approvals hostage.
                   "authority_demote_ttl_h": 168,
                   # Policy-gated internal approvals: a ready `approve` row at or under
                   # `internal_approve_max_grade` in one of `internal_approve_classes` is
                   # decided by the policy itself (`policy:internal_approve`), not queued for
                   # a seat that may not exist. 0 = off — the file's convention. Plans that
                   # would arm an operation or split a decomposition are never auto-decided:
                   # the gate reads the plan body and holds anything carrying `apply`,
                   # `command`, `cron`, or kind `decompose`.
                   "internal_approve_max_grade": 0,
                   "internal_approve_classes": ["improvement", "incident"]},
    # The breaker's unbound-gate recovery (2026-12-08). A gate whose failure class the Chair never
    # bound (`class_checks` unset or silent for it) carries `check_id` NULL, and `enter_probing`
    # refuses to open a gate that names no repair -- so without this every such gate waited on a
    # per-subject `holon lifecycle release`, forever, for faults that were transient. The sweep
    # below gives each unbound gate a BUDGET of automatic probes: the probe IS the test, and a
    # subject that fails every probe stays gated for the Chair. `unbound_probe_max = 0` turns the
    # sweep off (the pre-2026-12-08 behaviour: Chair release is the only exit).
    "breaker": {"class_checks": {},
                "unbound_probe_after_s": 900, "unbound_probe_max": 3,
                "unbound_probe_batch": 10},
    # M-4: memory's own logs. 0 = keep, like every other window here; the Chair names one.
    "retention": {"runs_days": 0, "messages_days": 0, "episodes_days": 0, "recall_log_days": 0,
                  "context_log_days": 0, "usage_log_days": 0,
                  "backup_max_age_days": 7, "backup_keep": 3},
    # Observability phase 2: `work.db` run-detail archival. `archive_run_detail_after_d` is the
    # age (days, closed runs only) past which `runs.telemetry` and `runs.failure_digest` are
    # snapshotted to `$HOLON_HOME/execution/archive/runs-detail.jsonl` and the columns cleared —
    # the thin numeric summary fields stay on the row. 0 = keep everything, the same convention
    # every window in this table follows; 14 is the value the phase-2 audit recommends.
    "gc": {"archive_run_detail_after_d": 0,
           # Wave B ledger archival: snapshot-then-collect into `execution/archive/*.jsonl`.
           # `archive_dispatches_after_d` archives TERMINAL dispatch rows (the `refused` noise);
           # `archive_outputs_after_d` moves aged outputs' heavy columns (body/documentation)
           # to JSONL and leaves a self-describing stub on the row — `body` is NOT NULL by
           # schema. 0 = keep, the convention every window in this file follows.
           "archive_dispatches_after_d": 0, "archive_outputs_after_d": 0},
    # Wave B anti-entropy sensor (`holon/integrity/entropy.py`, `holon doctor` check
    # `entropy.structural`): structural drift the lint rules cannot see — monoliths,
    # cross-department raw imports, near-duplicate forks. `max_module_loc` 0 = the size
    # check is off; `allowlist` is a list of path substrings for known tracked exceptions;
    # `dup_similarity`/`dup_min_lines` tune the fork fingerprint.
    "anti_entropy": {"max_module_loc": 0, "allowlist": [],
                     "dup_similarity": 0.70, "dup_min_lines": 60},
    # Wave 1: database maintenance + contention. `wal_checkpoint_every_min` keeps the -wal file
    # bounded (0 = never). `lock_contention_ms` / `lock_contention_busy` are the doctor thresholds
    # for the `db.lock_contention` check: a single write that waited longer than the former, or more
    # busy writes than the latter, since the last heartbeat flush, is a warning.
    "db": {"wal_checkpoint_every_min": 60, "lock_contention_ms": 1000, "lock_contention_busy": 200},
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
    # The adopted-automation registry's estate boundary (two-plane law, docs/BYLAWS.md §11):
    # `untracked_timer_prefixes` names the systemd-user timer name prefixes `holon doctor` treats
    # as THIS estate's business. A live timer matching a prefix that is neither adopted nor one of
    # the kernel's own units is `automation.untracked_timer` — the blind spot the registry exists
    # to close. Instance-specific prefixes (a department's own timer family) belong in the
    # instance's holon.toml, never in the kernel's defaults.
    "automations": {"untracked_timer_prefixes": ["holon-"]},
    # The universal admission gate (hardening wave B, `holon/integrity/admit.py`): every new or
    # modified script/plugin/skill/automation must pass the battery before it can go active.
    # `enabled=false` turns the feature off entirely; `enforce=false` keeps `holon admit`
    # usable as a checker but stops creation seams from refusing. `enforce_after` (ISO-8601)
    # is the grandfather epoch: files older than it are pre-gate legacy and are baselined on
    # first sight; set it to the deploy timestamp at rollout. `timeout_s` bounds each smoke
    # probe; `skip_smoke_kinds` names kinds exempt from the probe requirement.
    "admit": {"enabled": True, "enforce": True, "enforce_after": "",
              "timeout_s": 30, "skip_smoke_kinds": []},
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
                "evolution_retry_days": 0,
                # The stagnation sensor's second leg (hardening wave A): a department is
                # `failure-bound` when at least `stagnation_fail_rate` of its runs in the
                # 7-day window ended failed/timeout/abandoned — verified outputs alone let a
                # mostly-dead loop read healthy whenever one run got lucky.
                "stagnation_fail_rate": 0.6,
                # The proactive-efficiency sweep (`_efficiency_audit`): token outliers, idle
                # cadence backoff, the upgrade regression guard, and the `cap graduate` intake.
                # Hours; 0 = off. Six is the default because every part is a bounded SQL pass —
                # the expensive outcomes (an optimization task, a backoff step, a revert) are
                # each capped per cycle, so the audit itself cannot spend runaway tokens.
                "efficiency_audit_every_h": 6,
                # The graduation sweep's own cadence, weekly by default: `cap graduate` scans
                # the filesystem AND the telemetry tables, which is cheap but pointless hourly —
                # a capability earns its telemetry over days. Proposals land in `merge-audit
                # list`; the auditor below decides them.
                "graduate_sweep_every_h": 168,
                # The autonomous merge-audit auditor's cadence (daily): it decides pending
                # `kind: graduation` reviews against the `[governance] graduate_*` bar —
                # approve + promote verified cross-dept skills, reject noise, hold kernel-core.
                # Critical (non-graduation) merges are never touched. 0 = off.
                "merge_audit_every_h": 24,
                # The unreflective-loop sensor (daily): a department whose recurring work
                # keeps firing with zero artifact-verified progress across consecutive scans
                # is stagnant — the sensor opens a cross-department synthesis task and queues
                # a Tier-1 briefing row. Hours; 0 = off.
                "stagnation_every_h": 24},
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
    "notify": {"command": "", "dropped_marker": "",
               # Two-tier synthesized briefings (holon.execution.briefing): Tier-1 critical
               # interrupts (queued P0 rows, ready G4 approvals, stale open incidents) send
               # immediately, deduped per key; everything else batches into ONE executive
               # digest on this cadence. Hours; 0 = send whenever anything is pending.
               "briefing_every_h": 12,
               # Cooldown between repeats of the SAME Tier-1 key — a detector that keeps
               # firing must not page the Chair every heartbeat. Hours; 0 = no cooldown.
               "briefing_t1_cooldown_h": 6,
               # An incident open longer than this is a Tier-1 interrupt: it is unrecoverable
               # until someone treats it as one. Hours; 0 = incidents never escalate here.
               "briefing_incident_h": 24},   # e.g. a chat CLI with {message}; empty = no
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
    # The UX façade (holon/ux, `holon ux`): the shared projections every operator surface
    # reads. `doctor_cache_ttl_s` is the real TTL on the cached doctor summary inside
    # `ux pulse` — the full pass measured ~30 s, so a surface refresh must not pay it
    # every time. Seconds; 0 = never cache (every pulse runs doctor fresh).
    "ux": {"doctor_cache_ttl_s": 20},
    # The web console's Cloudflare Access gate (UX Wave 2, tools/web_console.py):
    # the tunneled hostname is admitted only with a verified Access JWT. Empty
    # team/aud = no Access application configured = every non-loopback Host
    # fails closed (403). Env vars (HOLON_WEB_ACCESS_*, HOLON_WEB_ALLOWED_EMAILS)
    # override the file when set. `allowed_emails` empty = any verified identity.
    "web": {"access_team_domain": "", "access_aud": "", "allowed_emails": [],
            "access_jwks_url": "", "lockscreen_mode": "always",
            "login_rate_limit": 5, "login_rate_window_s": 300,
            "api_rate_limit_per_min": 180, "jwt_ttl_s": 28800},
    # what employees may reach beyond their work's workdir; [scope.dept.<slug>] adds to it per department
    "scope": {"roots": [], "commands": [], "act_commands": [], "readonly": []},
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
                  "worktrees": False, "path_claims": False, "require_memory_isolation": False},
    # playbooks (docs/BYLAWS.md §12): refinement is due after refine_after runs on a version, on any verifier
    # failure or judge/verifier disagreement, or when a criterion averages below the pass bar over
    # min_judged results; a task class gets its first playbook after class_after verified results
    "playbooks": {"refine_after": 5, "min_judged": 2, "class_after": 3},
    # proactive efficiency (docs/BYLAWS.md §6): the healthy-side sensor. A recurring schedule
    # whose recent done instances average `token_outlier_mult` x its own baseline opens at most
    # `max_tasks_per_cycle` `efficiency-optimize` tasks per audit; `idle_runs` consecutive
    # zero-delta firings raise `schedules.backoff` by `backoff_step` (cap `backoff_max` windows)
    # and the first instance that writes anything restores it. Every verified skill/playbook
    # change is judged `upgrade_measure_h` later against the `upgrade_window_h` before it: a
    # failure/rework rise past `fail_rate_slack`, or tokens/run up `token_cost_mult` with no
    # verification gain over `upgrade_min_runs` runs, reverts the files and quarantines the
    # artifact for `quarantine_h`. `upgrade_content_max` bounds the revert payload stored in
    # settings; a bigger change is judged but marked unrevertible.
    "efficiency": {"token_recent_runs": 3, "token_baseline_runs": 12, "token_outlier_mult": 2.0,
                   "idle_runs": 3, "backoff_step": 1, "backoff_max": 12,
                   # The wake half of the same lever: a `wake` schedule whose dispatch is refused
                   # (empty queue, seat busy, breaker-held, unclaimable employee) climbs
                   # `schedules.backoff` by `wake_backoff_step` windows per refusal up to
                   # `wake_backoff_max`, and the first dispatch that claims work restores the
                   # authored cron. 0 step freezes it, the `backoff_step` contract.
                   "wake_backoff_step": 1, "wake_backoff_max": 12,
                   "max_tasks_per_cycle": 2,
                   "upgrade_measure_h": 24, "upgrade_window_h": 72, "upgrade_min_runs": 6,
                   "fail_rate_slack": 0.10, "token_cost_mult": 1.5,
                   "quarantine_h": 72, "upgrade_content_max": 32768,
                   # The `runs.telemetry` refinement pass (hardening wave A): chronic
                   # `Knowledge*` truncation, `kb_search_hits == 0`, or guard friction in
                   # the last `telemetry_window_h` hours opens ONE bounded
                   # `kernel:telemetry` task per signal per department — proposals, never
                   # auto-applied. `telemetry_min_runs` is the evidence floor so one noisy
                   # run cannot open work.
                   "telemetry_window_h": 72, "telemetry_min_runs": 3,
                   # The dossier regression probe's wall-clock bound (`holon/execution/
                   # dossier.py`). A probe command slower than 30s (a census-style
                   # verifier) timed out twice and recorded probed=1 on empty artefacts;
                   # the bound stays bounded, but the Chair raises it per instance or
                   # per invocation (--timeout) instead of hand-promoting around it.
                   "probe_timeout_s": 30},
    # objectives: reviewed when their pool finishes a cycle, and at least every review_every_days
    # The roster guard (2026-12-16): the enabled-recurring cap `Schedules._roster_guard`
    # refuses to light past, read live on every enable. 20 is the Chair-set roster cap.
    "roster": {"enabled_cap": 20},
    "objectives": {"review_every_days": 7},
    # Structured runtime telemetry (observability phase 1, hardened wave A): the JSONL event
    # log, `dispatch.log`, and every sibling append share ONE rotation bound. `max_mb` is the
    # per-file size cap in MiB (0 = never rotate); `keep` bounds the timestamped siblings.
    "runtime_log": {"max_mb": 32, "keep": 8},
    # smoke checks (docs/BYLAWS.md §13): [[smoke.checks]] for everyone, [[smoke.dept.<slug>.checks]] or
    # [smoke.dept.<slug>] file = "<toml with [[checks]]>" per department; a critical failure blocks the
    # department's agents until it passes; results are cached for every_min
    "smoke": {"checks": [], "every_min": 30, "timeout_s": 60},
    # the single-daemon supervisor (Phase 3): one long-lived `holon supervisor` that
    # replaces the per-tick `holon-tick.service` oneshots and the per-automation host
    # units. `max_workers` bounds the dispatch pool (20-50 in production); `tick_every_s`
    # is the in-daemon sweep cadence (the old 2-minute tick); `drain_timeout_s` bounds the
    # graceful-shutdown drain; `restart_backoff_s`/`restart_backoff_max_s` and
    # `restart_breaker` bound child restarts so a crash-loop cannot spin forever;
    # `watchdog_every_s` is the in-daemon `WATCHDOG=1` ping cadence (0 = off, except
    # under an armed systemd watchdog -- `WATCHDOG_USEC` exported -- where the daemon
    # pings at a quarter of the armed window; the out-of-tick `holon-watchdog` timer
    # is the N-1 backstop either way).
    "supervisor": {"max_workers": 24, "per_dept_fairness": 1, "tick_every_s": 120,
                   "drain_timeout_s": 30, "drift_check_s": 10, "restart_backoff_s": 1,
                   "restart_backoff_max_s": 60, "restart_breaker": 5, "watchdog_every_s": 0,
                   "shutdown_hard_s": 75,
                   # Phase 16A: the tick-coupled watchdog bound, the detached-spawn
                   # semaphore for non-supervised ticks, the unhealthy-child incident
                   # delay, and the inline integrity probe cadence (0 = off).
                   "max_tick_stale_s": 300, "detached_spawn_cap": 4,
                   "unhealthy_escalate_s": 300, "watch_probe_interval_s": 300,
                   # Phase 24A: snapshot+ migrate any behind shard before the daemon's
                   # children launch (the 0050/0051 SchemaBehind crash-loop fix).
                   "prestart_migrate": True},
    # Phase 16A inline integrity probe (`planes/platform/watch_probe`): which
    # EXTERNAL host units it observes passively (`is-active` only — it reports,
    # never manages; `BRIDGE_EXTERNAL_SYSTEM`).
    "watch_probe": {"external_units": ["holon-runner.service"]},
    # Phase 7/8B opt-in multi-repo control-plane cycle (disabled by default for legacy compat).
    "control_plane": {"enabled": False, "enqueue_evolution": False},
    # Phase 8B opt-in objective-graph task binding checks (auto-active in multi_repo mode).
    "graph": {"validate_objective_links": False, "strict_objective_binding": False},
    # Phase 5/6 immune anti-starvation lane quotas & cooldowns (`control_config.py`).
    "immune": {"base_cooldown_h": 6.0, "max_cooldown_h": 168.0,
               "operational_min_pct": 60, "immune_max_pct": 25, "evolution_min_pct": 15},
    # Phase 5 N-ops fresh-init self-evolution cadences (`control_config.py`).
    "evolution": {"emp_ops_n": 5, "emp_fail_streak": 2, "emp_cooldown_m": 15,
                  "hod_emp_evolutions_n": 5, "hod_ops_n": 25, "hod_cooldown_h": 6,
                  "ceo_hod_audits_n": 6, "ceo_ops_n": 100, "ceo_cooldown_h": 24,
                  "staleness_days": 7},
    # Phase 6 manifest-enforced directory janitor (`control_config.py`).
    "janitor": {"enabled": True, "max_git_blob_mb": 5.0,
                "quarantine_retention_days": 30, "auto_apply": False,
                "safe_auto_quarantine": False},
    # Phase 6 Boardroom Pack sizing and freshness (`control_config.py`).
    "board": {"budget_chars": 24000, "freshness_days": 7, "default_cadence": "weekly"},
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
CONFIG_KEYS["dept"] |= {"entrypoints", "undeclared", "objectives"}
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
    from holon.execution import agent_io as isolation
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


# EVERY STAGE A GATE CAN BE WRITTEN AT. `automation_gates` is keyed (subject_key, stage), and the
# stage is either a real pipeline stage or one of the breaker's own boundaries -- `record_failure`
# is called with the task's own stage, and `gated_subject_keys` also offers the four boundaries.
# `_rearm_gated` used to look its row up at a hardcoded `"execute"` in three places, so a gate
# recorded on any other stage could not be found at all. Measured 2026-11-24: 50 live gates, 39 at
# a stage other than `execute` (research 12, retro 8, plan 8, approve 8, repair 2, verify 1). A
# lookup that enumerates the key spaces but not the stage space is the same defect one field over.
_GATE_STAGES = tuple(STAGES) + tuple(BREAKER_BOUNDARIES)

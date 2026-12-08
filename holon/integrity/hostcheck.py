"""The host the kernel runs on: units, timers and launchers, checked from their FILES.

WHY THIS IS NOT IN `doctor.py`. `doctor` answers "is this INSTANCE whole": its state, its chain,
its schedules, its org. Every check it had read something the kernel itself wrote. The systems
the kernel runs ON -- systemd user units, timers, the launcher a `PATH` resolves -- were outside
every check, and on 2026-12-01 that cost the whole estate:

  - 10 user units in `failed`, none of which any kernel check could see;
  - 37 dead path references across 203 unit files, left by a directory reorganisation that moved
    the tree out from under them;
  - three units `active (running)` whose `ExecStart` names a path that no longer resolves -- the
    worst class, because `systemctl is-active` says green and the process dies on its next restart.

The distinction matters for the repair as much as the diagnosis: a dead INSTANCE record is
something the kernel can rewrite, and a dead HOST reference is something only a body or the
Chair can rewrite (a unit file is not the kernel's to own). So this module answers the first
question -- what on the host no longer resolves -- and returns the dead reference as a structured
field so `holon.integrity.heal` can offer the exact replacement instead of a description of it.

READS FILES, NEVER `systemctl`. The check runs on the heartbeat and must not need a seat at the
bus: a unit file is the unit's own declaration of what it needs, `systemctl is-failed` is a
best-effort bonus when the command exists and is skipped otherwise (a scratch instance has no
user bus at all, and a check that raised there would take the doctor sweep down with it).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

# The keys that name a filesystem path. `Environment`/`EnvironmentFile` are handled separately:
# a PYTHONPATH carries several, and an EnvironmentFile names one file rather than a root.
PATH_KEYS = ("ExecStart", "ExecStartPre", "ExecStartPost", "ExecStop", "ExecStopPost",
             "WorkingDirectory", "ReadWritePaths", "ReadOnlyPaths", "StateDirectory",
             "CacheDirectory", "LogsDirectory", "ConfigurationDirectory",
             "StandardOutput", "StandardError", "EnvironmentFile")

# Paths that are never a fault when absent: kernel pseudo-filesystems, and the unit's own
# specifier forms (%h is expanded before the check, but %t/%S depend on the caller's runtime).
PSEUDO = ("/proc/", "/sys/", "/dev/", "/run/", "/tmp/")

# A match is refused unless it reads like a path this unit OPENS: a URL (`//host/x`, from a
# Documentation line) and a flag fragment (`/wayland-`) matched the first version of the
# sweep and became noise the operator would have to triage by hand.


_UNIT_SUFFIXES = (".service", ".timer", ".socket", ".path", ".mount")

# An absolute path inside a command line or an Environment value. Deliberately conservative:
# it must start at a word boundary and may not contain shell metacharacters, because the point
# is to test the path the unit NAMES, not to tokenise arbitrary shell.
_PATH_RE = re.compile(r"(?<![\w.-])(/[\w./@+~:-]+)")


def _units_dir() -> Path:
    return Path.home() / ".config" / "systemd" / "user"


def launchers() -> list[Path]:
    """The paths a shell actually resolves `holon` from, in PATH order."""
    return [Path.home() / "bin" / "holon", Path.home() / ".local" / "bin" / "holon"]


# The instance's own smoke checks spell a path under the instance root two ways:
# `os.environ['HOLON_HOME']+'/capabilities/...'` (a concat whose quoted suffix the path
# regex would otherwise read as an absolute path under `/`) and `$HOLON_HOME/...`.
# Both are rewritten to the real absolute path BEFORE extraction, so the suffix is not
# mistaken for a subject that moved. Measured live 2026-12-08: `candidate-profile-parses`
# reads `os.environ['HOLON_HOME']+'/capabilities/identity/...'` and was reported as a dead
# subject while its file sat healthy under the instance root.
_HOLON_HOME_IDIOM = re.compile(
    r"(?:os\.environ\[(['\"])HOLON_HOME\1\]|os\.environ\.get\((['\"])HOLON_HOME\2(?:\s*,[^)]*)?\)"
    r"|\$\{HOLON_HOME\}|\$HOLON_HOME)(\s*\+\s*(['\"])(/[\w./@+~:-]*)\4)?")


def _expand(value: str, holon_home: str | None = None) -> str:
    out = value.replace("%h", str(Path.home())).replace("%%", "%")
    if holon_home:
        def _sub(m):
            suffix = m.group(5) or ""
            return holon_home + suffix
        out = _HOLON_HOME_IDIOM.sub(_sub, out)
    return out


def _unit_paths(text: str) -> list[tuple[str, str]]:
    """Every (key, absolute path) a unit file declares.

    `Environment=PYTHONPATH=/a:/b` contributes two; `ExecStart=/usr/bin/env holon tick`
    contributes one (`/usr/bin/env`), and the `holon` after it is deliberately not guessed at:
    a bare word is resolved by the unit's PATH, which is a runtime fact and not a file.
    """
    got: list[tuple[str, str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("#", ";", "[")) or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if key.startswith("Environment") and "=" in value:
            value = value.split("=", 1)[1]          # Environment=NAME=/path -> /path
        elif key not in PATH_KEYS:
            continue
        for piece in value.split(":"):
            for m in _PATH_RE.finditer(_expand(piece)):
                got.append((key, m.group(1)))
    return got


def _dead(path: str) -> bool:
    if not path.startswith("/") or path.startswith(PSEUDO) or "%" in path:
        return False
    if "//" in path or path.count("/") < 2 or path.endswith(("-", "=")):
        return False
    return not Path(path).exists()


def scan(k, units: Path | None = None, all_units: bool = False) -> list[dict]:
    """Every dead reference the host declares for THIS instance.

    `all_units` widens the sweep from the units that name this instance's `HOLON_HOME` to every
    user unit on the machine. That is the operator's call (`[healing] host_units`): a kernel that
    adopted no foreign unit must not page the Chair about somebody else's broken backup job, and
    an estate that runs its operations as foreign units wants exactly the opposite.
    """
    out: list[dict] = []
    root = str(getattr(k.home, "root", "") or "")
    directory = units or _units_dir()
    files: list[Path] = []
    if directory.is_dir():
        files = sorted(p for p in directory.iterdir() if p.suffix in _UNIT_SUFFIXES)

    # THE FAILED-UNIT SWEEP OBEYS THE SAME SCOPE AS THE DEAD-PATH SWEEP. It used to receive the
    # unfiltered directory listing, so a kernel that adopted no foreign unit still reported every
    # failed unit on the host (`android-webcam`, `dotfiles-backup`, …) and a healthy instance was
    # never clean. Only units that name this instance's home are in scope unless the operator
    # widened the sweep.
    relevant: list[Path] = []
    for path in files:
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if not all_units and root and root not in _expand(text):
            continue
        relevant.append(path)
        for key, dead in _unit_paths(text):
            if not _dead(dead):
                continue
            out.append({"severity": "error", "check": "unit.dead_path",
                        "subject": str(path), "key": key, "path": dead,
                        "message": (f"unit {path.name} names {dead} in {key}, which does not exist: "
                                    f"the unit will fail on its next start (a restart is enough to "
                                    f"surface it, so an `active` unit in this state is one crash "
                                    f"away from being a dead one)")})
    out.extend(_failed_units(relevant, all_units))
    out.extend(_launchers(root))
    return out


def _failed_units(files: list[Path], all_units: bool) -> list[dict]:
    """Best effort: the units the systemd user manager already reports as failed.

    One bulk call rather than one per unit (measured: 203 `systemctl` spawns cost seconds on the
    heartbeat, and the answer is the same for every unit in a single listing).
    """
    names = {p.name for p in files}
    templates = {n.split("@")[0] + "@" for n in names if "@" in n}
    if not names or not shutil.which("systemctl"):
        return []
    try:
        r = subprocess.run(["systemctl", "--user", "list-units", "--failed", "--plain",
                            "--no-legend", "--no-pager"],
                           capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return []
    if r.returncode not in (0,):
        return []
    out = []
    for line in (r.stdout or "").splitlines():
        # UNIT LOAD ACTIVE SUB DESCRIPTION -- an instance of a template (`foo@bar.service`) has no
        # file of its own, so it is matched by its template. Missing that is why two failed
        # `loo-quote@…` instances were invisible to the first version of this check while the
        # listing that carries them was already in hand.
        cols = line.split()
        if not cols:
            continue
        unit = cols[0]
        if unit not in names and not ("@" in unit and unit.split("@")[0] + "@" in templates):
            continue
        active = cols[2] if len(cols) > 2 else "failed"
        sub = cols[3] if len(cols) > 3 else ""
        state = active if active == sub or not sub else f"{active} ({sub})"
        out.append({"severity": "error", "check": "unit.failed", "subject": unit,
                    "message": (f"unit {unit} is {state}: the system tried to run it and it did "
                                f"not come up")})
    return out


def _launchers(root: str) -> list[dict]:
    """A launcher that resolves to nothing is how `holon` leaves the PATH after a reorg."""
    out = []
    for p in launchers():
        if not (p.is_symlink() or p.exists()):
            continue
        target = p.resolve() if p.exists() else None
        if target is not None:
            continue
        dead = os.readlink(p) if p.is_symlink() else "(not a symlink)"
        out.append({"severity": "error", "check": "launcher.dead", "subject": str(p), "path": dead,
                    "message": (f"the launcher {p} resolves to {dead}, which does not exist: every "
                                f"command a PATH looks up through it fails with 'No such file or "
                                f"directory', including the heartbeat's own `holon tick`")})
    return out

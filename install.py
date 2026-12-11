#!/usr/bin/env python3
"""Install Holon from this checkout onto a machine, cold or warm. Safe to run again.

    python3 install.py                                   # SQLite instance at ~/holon, Chair key, `holon` on PATH
    python3 install.py --systemd [--heartbeat]           # user units; --heartbeat also dispatches work

1. checks the dependencies: Python (3.11+) and SQLite (3.35+). Everything else is optional and
   checked only when used: a harness (each adapter installer checks its own), a systemd user
   session (only for the units);
2. `holon init`: creates the instance (holon.toml, work.db and memory.db at the latest migration)
   and the Chair key (~/.config/holon/keys/<instance>.chair, 0600); an existing instance is migrated;
3. puts a `holon` launcher in --bin-dir;
4. with --systemd: writes the user units (holon-tick or, with --supervisor, the holon.service
   daemon; the watchdog ships and is enabled by default) and, with --heartbeat, enables the
   dispatch loop. The heartbeat dispatches work to employees, so it starts only with
   --heartbeat;
5. runs `holon doctor`, then prints the onboarding runbook: the adapter, hires and approvals that
   turn a bare instance into a working organization (README.md §Usage walks the same steps).

The Notion mirror (`adapters/notion`) was retired in UX Wave 1: the operator surface is now the
`holon ux` projections over Telegram and the web console, and a mirror that only ever reported
its own staleness was noise, not a dashboard.
"""

from __future__ import annotations

import argparse
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(cmd: list[str], env: dict, check: bool = True, quiet: bool = False) -> subprocess.CompletedProcess:
    print("  $ " + " ".join(cmd), flush=True)
    out = subprocess.run(cmd, env=env, text=True, capture_output=True)
    for line in (out.stderr if quiet else out.stdout + out.stderr).strip().splitlines():
        print("    " + line)
    if check and out.returncode:
        raise SystemExit(f"failed ({out.returncode}): {' '.join(cmd)}")
    return out


def holon(env: dict, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return run([sys.executable, "-m", "holon", *args], env, check)


def unit(name: str, home: Path, extra_env: dict) -> str:
    text = (ROOT / "adapters" / "systemd" / name).read_text()
    text = text.replace("Environment=HOLON_HOME=%h/holon", f"Environment=HOLON_HOME={home}")
    text = text.replace("<holon-checkout>", str(ROOT))
    # the launcher stays on PATH: pinning this checkout's own bin/holon into the unit means a
    # machine cannot move or delete the tree it installed from without every tick dying with
    # "file not found", and nothing says why. The template's `/usr/bin/env holon` resolves the
    # launcher through the PATH the unit already sets, which survives a move.
    env_lines = "".join(f"Environment={k}={v}\n" for k, v in extra_env.items())
    return text.replace("[Service]\n", "[Service]\n" + env_lines, 1)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--home", default=os.environ.get("HOLON_HOME", "~/holon"), help="the instance directory")
    ap.add_argument("--bin-dir", help="where the `holon` launcher goes (default: the first of "
                    "~/.local/bin or ~/bin that is on PATH)")
    ap.add_argument("--repoint", action="store_true", help="replace a launcher that belongs to "
                    "another checkout (the installer stops and names both otherwise)")
    ap.add_argument("--systemd", action="store_true", help="write the user units")
    ap.add_argument("--supervisor", action="store_true",
                    help="write adapters/systemd/holon.service (the single-daemon supervisor) instead of "
                         "the per-tick holon-tick oneshot; keep holon-watchdog as the N-1 backstop")
    ap.add_argument("--heartbeat", action="store_true", help="also enable the dispatch loop")
    ap.add_argument("--no-watchdog", action="store_true",
                    help="skip the out-of-tick watchdog units (installed and enabled by default)")
    ap.add_argument("--systemd-dir", default="~/.config/systemd/user")
    ap.add_argument("--no-start", action="store_true", help="write the units without enabling them")
    a = ap.parse_args(argv)
    home, bin_dir = Path(a.home).expanduser().resolve(), Path(a.bin_dir or "").expanduser() if a.bin_dir else \
        next((d for d in (Path("~/.local/bin").expanduser(), Path("~/bin").expanduser())
             if d.is_dir() and str(d) in os.environ.get("PATH", "")), Path("~/bin").expanduser())
    path_dirs = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    if str(bin_dir) not in path_dirs:
        print(f"  ⚠ {bin_dir} is not on PATH: shells will not find `holon` (add it, or pass --bin-dir)")

    print("1. prerequisites")
    if sys.version_info < (3, 11):
        raise SystemExit(f"Python 3.11+ is required (this is {sys.version.split()[0]})")
    if sqlite3.sqlite_version_info < (3, 35):
        raise SystemExit(f"SQLite 3.35+ is required (this Python has {sqlite3.sqlite_version})")
    print(f"  python {sys.version.split()[0]}, sqlite {sqlite3.sqlite_version}")

    env = {**os.environ, "HOLON_HOME": str(home), "PYTHONPATH": str(ROOT)}
    print(f"2. instance at {home}")
    home.mkdir(parents=True, exist_ok=True)
    holon(env, "init")

    print(f"3. launcher in {bin_dir}")
    bin_dir.mkdir(parents=True, exist_ok=True)
    launcher = bin_dir / "holon"
    if launcher.is_symlink():
        target = Path(os.path.realpath(launcher))
        if ROOT not in target.parents and not a.repoint:
            raise SystemExit(f"{launcher} belongs to another checkout:\n  {launcher} -> {target}\n"
                             f"  this installer: {ROOT}\n"
                             "  pass --repoint to make this checkout the installation, or install "
                             "that checkout instead")
    if launcher.is_symlink() or not launcher.exists():
        launcher.unlink(missing_ok=True)
        launcher.symlink_to(ROOT / "bin" / "holon")
        print(f"  {launcher} -> {ROOT / 'bin' / 'holon'}")
    else:
        print(f"  {launcher} exists and is not a link; left alone")

    if a.systemd:
        print("4. systemd user units")
        dest = Path(a.systemd_dir).expanduser()
        dest.mkdir(parents=True, exist_ok=True)
        # `isolated` is the kernel's own answer, not a second read of the config: the agent
        # user can come from the root script's record when holon.toml is silent (measured
        # 2026-10-26 on a fresh instance: this line read the TOML directly, saw no
        # `[isolation] agent_user`, and wrote no broker unit — so the activation sequence broke
        # at step 3 for exactly the instances the record was built for).
        from holon.core.paths import Home as _Home
        from holon.execution.service import Kernel as _Kernel
        isolated = bool(_Kernel(_Home(home)).isolation)
        # Phase 3: with --supervisor, the single daemon (holon.service) replaces the
        # per-tick holon-tick oneshot; the watchdog is appended below by the same
        # --no-watchdog gate, and the broker is the daemon's own child, not a unit.
        names = (["holon.service"] if a.supervisor
                 else ["holon-tick.service", "holon-tick.timer"]) \
            + (["holon-broker.service"] if isolated and not a.supervisor else [])
        # N-1: the out-of-tick watchdog ships and is enabled BY DEFAULT (0.4) -- it is the one unit
        # that survives a dead tick to say so, so a heartbeat install without it is the exact gap
        # that let a dead tick go unnoticed. `--no-watchdog` is the deliberate opt-out.
        if not a.no_watchdog:
            names += ["holon-watchdog.service", "holon-watchdog.timer"]
        for name in names:
            (dest / name).write_text(unit(name, home, {}))
            print(f"  wrote {dest / name}")
        if not a.no_start:
            # The watchdog timer is enabled by default (it watches the heartbeat's clock); the tick
            # timer (or, with --supervisor, the single daemon) only with --heartbeat. `--no-watchdog`
            # drops both the units and the enable.
            start = (["holon.service"] if (a.heartbeat and a.supervisor)
                     else ["holon-tick.timer"] if a.heartbeat else []) \
                + (["holon-watchdog.timer"] if not a.no_watchdog else []) \
                + [n for n in names if "broker" in n]
            run(["systemctl", "--user", "daemon-reload"], env)
            if start:
                run(["systemctl", "--user", "enable", *start], env)
                run(["systemctl", "--user", "restart", *[n for n in start if n.endswith(".service")]], env)
                if "holon-tick.timer" in start:
                    run(["systemctl", "--user", "start", "holon-tick.timer"], env)
                # N-1: the watchdog is enabled and started by default, not left for a manual step --
                # the whole gap it closes is "nothing was watching when the tick died".
                if "holon-watchdog.timer" in start:
                    run(["systemctl", "--user", "start", "holon-watchdog.timer"], env)
            if not a.heartbeat:
                unit_name = "holon.service" if a.supervisor else "holon-tick.timer"
                print(f"  heartbeat written, not started: systemctl --user enable --now {unit_name}")
    else:
        print("5. systemd: skipped (--systemd writes the units)")

    print("6. doctor")
    holon(env, "doctor", check=False)
    print(f"""
Onboarding runbook — instance ready at {home}.

`bin/holon` resolves this instance on its own, so a bare `holon <command>` at a shell works. This
line used to read "(export HOLON_HOME={home})" — an instruction to the human to work around a
launcher that did not know where its own instance was, when the fix belonged in the launcher. All
seven systemd units already carried the variable; only the interactive path was left out. Pass
`--home` or export `HOLON_HOME` only when you mean a DIFFERENT instance.

1. A body: install one harness adapter (five ship an installer; docs/CONTRACT.md §7 for any other)
     python3 {ROOT}/adapters/zeroclaw/install.py --holon-home {home} --allow <a work directory>
     python3 {ROOT}/adapters/jcode/install.py --holon-home {home} \\
         --base-url <model gateway>/v1 --model <model> --api-key-file <key file>
     python3 {ROOT}/adapters/hermes/install.py --holon-home {home} …    # same flags as jcode
     python3 {ROOT}/adapters/operant/install.py --holon-home {home} …   # same flags as jcode
     python3 {ROOT}/adapters/deepseek-harness/install.py --holon-home {home} …  # same flags as jcode
     holon adapter test <name>          # conformance: a few real runs in a scratch organization
   Any OpenAI-compatible endpoint works as the model gateway; keys go in files, never arguments.
2. The organization (docs/BYLAWS.md has the full command reference):
     holon hr hire --dept executive --slot ceo --name <name> --title CEO --driver <harness> \\
         --jd @<file> --reason "founding CEO" --status active
     holon dept create <slug> --name "<Name>" --mission "<mission>" --profile light
     holon hr hire --dept <slug> --slot lead --name <name> --title "Head of <Name>" \\
         --driver <harness> --jd @<file> --reason "founding head"
3. First work:
     holon task add "<what must be true>" --intent "<why>" --dept <slug>
4. THE BOUNDARY — REQUIRED BEFORE ANY BODY RUNS. Agents as their own OS user through a
   broker, so a confused body cannot read the Chair's key or another department's tree:
     holon isolation plan              (writes the root script to
                                        $HOLON_HOME/isolation/setup.sh)
     sudo sh $HOLON_HOME/isolation/setup.sh      (as root: the user, the runner, the grants
                                                  only root may set)
     holon isolation apply --force     (the fence, and the read-back that proves it)
   This is not hardening: without it every body runs as the kernel's own user with the
   Chair's reach, and every isolation guard in the tree is decorative. With --systemd the
   broker unit is written only when this step has been done.
5. Run it: holon tick    (with --systemd: systemctl --user enable --now holon-tick.timer)
6. Steer it: holon status shows your queue; approve with holon plan approve <id> --note "…",
   or reject with what to change. holon metrics --dept <slug> is the feedback; holon lint &&
   holon doctor are the health checks. Every command: holon help
7. Prove it is stood up, not merely installed:
     holon doctor --cold-start        (the boundary, departments, people, a dispatch that
                                       landed -- a green `holon doctor` on an EMPTY instance
                                       says nothing about any of them)
   then take a backup, because the organization exists nowhere else:
     holon backup --to <dir>          (carries every instance tree; a restore is the only
                                       way back)""")
    return 0


if __name__ == "__main__":
    sys.exit(main())

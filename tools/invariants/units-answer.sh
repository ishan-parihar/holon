#!/bin/sh
# AD: every capability answers its own contract (its manifest's health command).
# A probe that fails because the WORLD is down is a monitor, not an invariant — but a probe
# that fails because the capability cannot run is this invariant, violated.
#
# The instance root comes from the environment, never from a path written here: a host path in
# this file is instance specifics in the distribution (AGENTS.md law 2, and `lint scrub.home`
# says so). The health subprocess inherits the ambient HOME rather than one named here.
set -u
: "${HOLON_HOME:?units-answer: HOLON_HOME is not set, so the instance cannot be located}"
exec "${HOLON_PYTHON:-python3}" - <<'PY'
import os, pathlib, subprocess, sys, tomllib
H = pathlib.Path(os.environ["HOLON_HOME"])
bad = []
for u in sorted((H / "bylaws" / "units").glob("*.toml")):
    for s in tomllib.load(open(u, "rb")).get("services") or []:
        cmd = (s or {}).get("health")
        if not cmd:
            continue
        r = subprocess.run(["bash", "-lc", cmd], capture_output=True)
        if r.returncode != 0:
            bad.append((u.stem, s.get("id"), (r.stdout + r.stderr).decode()[:120].strip()))
for b in bad:
    print("units-answer: FAIL", b)
print(f"units-answer: {'ok' if not bad else str(len(bad)) + ' failing'}")
sys.exit(1 if bad else 0)
PY

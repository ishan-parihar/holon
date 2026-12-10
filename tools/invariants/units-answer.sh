#!/bin/sh
# AD: every capability answers its own contract (its manifest's health command).
# A probe that fails because the WORLD is down is a monitor, not an invariant — but a probe
# that fails because the capability cannot run is this invariant, violated.
#
# The instance root comes from the environment, never from a path written here: a host path in
# this file is instance specifics in the distribution (AGENTS.md law 2, and `lint scrub.home`
# says so). The health subprocess inherits the ambient HOME rather than one named here.
#
# The probes run CONCURRENTLY (hardening wave B): measured live, ~61 serial health commands
# cost 60-120 s inside every invariants pass — the single largest per-tick cost on the
# instance. Each probe keeps its own bounded timeout so one wedged unit cannot stall the
# sweep, and results print in registry order so the report is stable.
set -u
: "${HOLON_HOME:?units-answer: HOLON_HOME is not set, so the instance cannot be located}"
exec "${HOLON_PYTHON:-python3}" - <<'PY'
import os, pathlib, subprocess, sys, tomllib
from concurrent.futures import ThreadPoolExecutor
H = pathlib.Path(os.environ["HOLON_HOME"])
PROBE_TIMEOUT_S = int(os.environ.get("UNITS_ANSWER_TIMEOUT_S", "45"))
WORKERS = 12

probes = []
for u in sorted((H / "bylaws" / "units").glob("*.toml")):
    for s in tomllib.load(open(u, "rb")).get("services") or []:
        cmd = (s or {}).get("health")
        if cmd:
            probes.append((u.stem, s.get("id"), cmd))

def run(probe):
    unit, sid, cmd = probe
    try:
        r = subprocess.run(["bash", "-lc", cmd], capture_output=True,
                           timeout=PROBE_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return (unit, sid, f"health probe timed out ({PROBE_TIMEOUT_S}s)")
    if r.returncode != 0:
        return (unit, sid, (r.stdout + r.stderr).decode()[:120].strip())
    return None

with ThreadPoolExecutor(max_workers=WORKERS) as pool:
    bad = [b for b in pool.map(run, probes) if b]
for b in bad:
    print("units-answer: FAIL", b)
print(f"units-answer: {'ok' if not bad else str(len(bad)) + ' failing'}")
sys.exit(1 if bad else 0)
PY

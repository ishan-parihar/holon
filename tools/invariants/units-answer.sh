#!/bin/sh
# AD: every capability answers its own contract (its manifest's health command).
# A probe that fails because the WORLD is down is a monitor, not an invariant — but a probe
# that fails because the capability cannot run is this invariant, violated.
set -u
exec /home/ishanp/organism/mcp-venv/bin/python - <<'PY'
import os, pathlib, subprocess, sys, tomllib
H = pathlib.Path("/home/ishanp/holon")
bad = []
for u in sorted((H / "bylaws" / "units").glob("*.toml")):
    for s in tomllib.load(open(u, "rb")).get("services") or []:
        cmd = (s or {}).get("health")
        if not cmd:
            continue
        r = subprocess.run(["bash", "-lc", cmd], capture_output=True,
                           env={**os.environ, "HOME": "/home/ishanp"})
        if r.returncode != 0:
            bad.append((u.stem, s.get("id"), (r.stdout + r.stderr).decode()[:120].strip()))
for b in bad:
    print("units-answer: FAIL", b)
print(f"units-answer: {'ok' if not bad else str(len(bad)) + ' failing'}")
sys.exit(1 if bad else 0)
PY

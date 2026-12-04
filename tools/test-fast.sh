#!/usr/bin/env bash
# Fast suite: unit + contract tests, with the heavy subprocess E2E excluded.
#
# The full `python3 -m unittest discover -s tests -t .` runs real subprocess E2E (install,
# push_and_schedules, doctor_smoke, bridge, the 20-worker WAL stress) and takes minutes. This
# script runs everything EXCEPT that denylist, so a new fast test is picked up automatically and
# only a genuinely slow module has to be added to SLOW. The denylist is guarded by
# tests/test_test_split.py, so it cannot rot into naming a module that no longer exists. The
# remaining step to a strict <30s fast tier is per-module timing to grow SLOW beyond the E2E set.
set -euo pipefail
cd "$(dirname "$0")/.."
export TMPDIR="${TMPDIR:-$PWD/.test-tmp}"
mkdir -p "$TMPDIR"

SLOW="test_install test_push_and_schedules test_doctor_smoke test_bridge_r2 test_bridge_shape test_wal_concurrency"

mods=$(SLOW="$SLOW" python3 - <<'PY'
import os
slow = set(os.environ.get("SLOW", "").split())
for f in sorted(os.listdir("tests")):
    if f.startswith("test_") and f.endswith(".py"):
        m = f[:-3]
        if m not in slow:
            print(f"tests.{m}")
PY
)

exec python3 -m unittest $mods
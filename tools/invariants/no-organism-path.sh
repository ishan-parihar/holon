#!/bin/sh
# AD-002: no live surface depends on the retired organism POOL TREE (~/organism/organism and its strata).
# The platform root (~/organism: the shared venv, the research lib, bin) is a separate migration item
# and is deliberately not this invariant's subject.
# The instance root comes from the environment, never from a path written here: a host path in
# this file is instance specifics in the distribution (AGENTS.md law 2, and `lint scrub.home`
# says so), which is the same reasoning `agent-reach.py` records at its top. `Kernel._check_env`
# exports HOLON_HOME for every command the kernel runs, so an absent value is a wrong caller,
# not a licence to guess. The interpreter resolves the same way, with `python3` as the
# default rather than one host's venv.
set -u
: "${HOLON_HOME:?no-organism-path: HOLON_HOME is not set, so the instance cannot be located}"
exec "${HOLON_PYTHON:-python3}" - <<'PY'
import os, pathlib, sys
H = pathlib.Path(os.environ["HOLON_HOME"])
POOL = ("organism/organism", '"organism", "organism"', "'organism', 'organism'")
STRATA = ("organism/ventures", "organism/foundations", "organism/cortex", "organism/swarm",
          '"organism", "ventures"', '"organism", "foundations"')
skip = ("tmp_trash", "backups/", ".bak", "__pycache__", "graveyard")
hits = []
for root in (H/"departments", H/"capabilities", H/"bylaws"):
    for f in root.rglob("*"):
        if f.suffix not in (".py", ".sh", ".toml") or not f.is_file(): continue
        if any(x in str(f) for x in skip): continue
        try: lines = f.read_text(errors="replace").splitlines()
        except Exception: continue
        for i, line in enumerate(lines, 1):
            code = line.strip()
            if code.startswith("#") or code.startswith("//"): continue
            if any(p in line for p in POOL) or any(s in line for s in STRATA):
                hits.append(f"{f}:{i}: {code[:110]}")
for h in hits[:12]: print("no-organism-path:", h)
print(f"no-organism-path: {'ok' if not hits else str(len(hits)) + ' live reference(s) to the retired pool tree'}")
sys.exit(1 if hits else 0)
PY

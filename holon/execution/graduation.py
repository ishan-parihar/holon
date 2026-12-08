"""`cap graduate`'s scan, kernel-side (2026-12-08, proactive efficiency wave).

The scan used to live only in `holon/cli/integrity.py`, which meant the ONLY way a capability
candidate ever reached `merge-audit list` was a human typing `holon cap graduate`. The
`[cadence] graduate_sweep_every_h` sweep calls `sweep()` on the heartbeat so clean candidates
arrive on their own — still proposals, never merges: the merge-audit queue and the auditor stay
the single intake owner, exactly as the CLI command documents.

`cli/integrity.py` re-exports `scan`/`telemetry`/`queue` under its historical underscore names so
`tests/test_cap_graduate.py` and any operator muscle memory keep working.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

# Host-path shapes a candidate must not carry into the universal kernel. The same two the
# scrub lint pack reads: a home directory, and the `Home(root=...)` repr-as-path shape.
_GRAD_HOME = re.compile(r"/home/[A-Za-z0-9_.-]+/|/Users/[A-Za-z0-9_.-]+/|~/")


def _parametrize_paths(text: str, home: Path) -> tuple[str, int]:
    """Replace host-specific paths with `{workdir}` / `$HOLON_HOME`, returning (text, n).

    A capability graduates by becoming host-independent; a literal `/home/<user>/...` or
    the instance root baked into a script is the thing that stops it. Parametrizing before
    scoring means the score reflects the portable form, not the operator's machine.
    """
    n = 0
    text, k1 = _GRAD_HOME.subn("{workdir}/", text)
    n += k1
    text, k2 = re.subn(re.escape(str(home)), "$HOLON_HOME", text)
    n += k2
    return text, n


def _scrub_clean(text: str) -> list[str]:
    """Blockers a candidate still carries after parametrization (the pack_scrub shapes)."""
    out = []
    if _GRAD_HOME.search(text):
        out.append("a host home path survives parametrization")
    if "Home(root=" in text or "PosixPath(" in text:
        out.append("a stringified Home/PosixPath repr survives (scrub.path shape)")
    return out


def scan(k) -> dict:
    """Scan every graduation source, score by runs telemetry, scrub, and stage candidates."""
    from holon.execution import automations
    home = k.home.root
    rows: list[dict] = []
    by_name: dict[str, list[str]] = {}

    # source 1: department-tailored skills
    skills_root = home / "skills"
    if skills_root.is_dir():
        for dept_dir in sorted(skills_root.glob("@*")):
            if dept_dir.is_dir():
                for skill in sorted(p for p in dept_dir.iterdir() if p.is_dir()):
                    by_name.setdefault(skill.name, []).append(dept_dir.name.lstrip("@"))
    for name, depts in sorted(by_name.items()):
        files = [p for p in skills_root.glob(f"@*/{name}/**/*") if p.is_file()]
        text, nparam = _parametrize_paths(
            "\n".join(p.read_text(errors="replace") for p in files), home)
        blockers = _scrub_clean(text)
        rows.append({"kind": "skill", "name": name, "departments": sorted(depts),
                     "reuse": len(depts), "files": len(files), "proposed": f"holon/skills/{name}",
                     "portable": not blockers, "blockers": blockers, "parametrized": nparam,
                     "_text": text})

    # source 2: unit manifests
    units_root = home / "bylaws" / "units"
    if units_root.is_dir():
        for unit in sorted(units_root.glob("*.toml")):
            text, nparam = _parametrize_paths(unit.read_text(errors="replace"), home)
            blockers = _scrub_clean(text)
            rows.append({"kind": "unit", "name": unit.stem, "departments": [], "reuse": 1,
                         "files": 1, "proposed": f"holon/bylaws/units/{unit.stem}.toml",
                         "portable": not blockers, "blockers": blockers, "parametrized": nparam,
                         "_text": text})

    # source 3: department scripts ($HOLON_HOME/departments/*/scripts)
    dept_root = home / "departments"
    if dept_root.is_dir():
        for dept_dir in sorted(p for p in dept_root.iterdir() if p.is_dir()):
            scripts = dept_dir / "scripts"
            if not scripts.is_dir():
                continue
            for sc in sorted(scripts.glob("*.py")):
                if sc.name == "__init__.py":
                    continue
                text, nparam = _parametrize_paths(sc.read_text(errors="replace"), home)
                blockers = _scrub_clean(text)
                rows.append({"kind": "script", "name": f"{dept_dir.name}/{sc.stem}",
                             "departments": [dept_dir.name], "reuse": 1, "files": 1,
                             "proposed": f"holon/departments/{dept_dir.name}/scripts/{sc.name}",
                             "portable": not blockers, "blockers": blockers, "parametrized": nparam,
                             "_text": text})

    # source 4: the automations registry (adopted + native rows). Always emits a summary
    # row so the source is visibly consulted -- an empty registry is a fact, not an absence.
    try:
        reg = automations.list_all(k)
        for a in reg:
            rows.append({"kind": "automation", "name": a.get("title") or a.get("ref"),
                         "departments": [a["dept"]] if a.get("dept") else [], "reuse": 1,
                         "files": 1, "proposed": f"holon/automations/{a.get('ref')}",
                         "portable": True, "blockers": [], "parametrized": 0,
                         "_text": json.dumps(a, default=str)})
        if not reg:
            rows.append({"kind": "automation", "name": "(registry empty)", "departments": [],
                         "reuse": 0, "files": 0, "proposed": "", "portable": True,
                         "blockers": [], "parametrized": 0, "_text": ""})
    except Exception as e:
        rows.append({"kind": "automation", "name": "(registry unreadable)", "departments": [],
                     "reuse": 0, "files": 0, "proposed": "", "portable": False,
                     "blockers": [f"automations registry unreadable: {type(e).__name__}: {e}"],
                     "parametrized": 0, "_text": ""})

    # score by REAL execution telemetry: runs that exercised this capability's work
    tel = telemetry(k)
    candidates, rejected = [], []
    for r in rows:
        runs = tel.get(r["name"], 0)
        r["runs"] = runs
        # reuse*2 + files + log(runs) - blockers; no telemetry -> not a candidate (OPEN-5)
        r["score"] = (r["reuse"] * 2 + (2 if r["files"] else 0)
                      + (int(math.log2(runs + 1)) if runs else 0)
                      - (10 if r["blockers"] else 0))
        r.pop("_text", None)
        if r["portable"] and r["score"] > 0 and runs > 0:
            candidates.append(r)
        else:
            rejected.append(r)
    candidates.sort(key=lambda r: (-r["score"], r["name"]))
    return {"scanned_rows": rows, "candidates": candidates, "rejected": rejected,
            "home": str(home)}


def telemetry(k) -> dict[str, int]:
    """How many runs exercised each capability, from work.db `runs` (not fs mtimes).

    A skill/script graduates on PROVEN use. The join is runs -> the work's task_class/skill
    attribution recorded at compile (`run_skills`) plus the capability closure
    (`run_capabilities`); a name's count is the number of runs that loaded or could use it.
    """
    counts: dict[str, int] = {}
    try:
        for name, n in k.wconn.execute(
                "SELECT skill, count(DISTINCT run_id) FROM run_skills GROUP BY skill"):
            counts[name] = n
        for unit, n in k.wconn.execute(
                "SELECT unit, count(DISTINCT run_id) FROM run_capabilities GROUP BY unit"):
            counts[unit] = counts.get(unit, 0) + n
    except Exception:
        pass
    return counts


def queue(k, cand: dict) -> dict:
    """Enqueue one clean graduation candidate into merge-audit list (the single intake owner)."""
    from holon.execution import workspace
    return workspace.queue_merge_audit(k.home.runtime_dir, {
        "repo": cand["proposed"], "branch": f"graduate/{cand['kind']}/{cand['name']}",
        "commit": "", "work_id": None, "kind": "graduation",
        "candidate": {kk: vv for kk, vv in cand.items()},
        "note": f"cap graduate: {cand['kind']} {cand['name']} score={cand['score']} runs={cand['runs']}"})


def sweep(k) -> dict:
    """One cadence-driven pass: scan, then queue each candidate NOT already in merge-audit.

    Dedupe matters here in a way it does not for the CLI: `queue_merge_audit`'s id is a hash of
    repo+branch+commit, and a graduation's commit is always "" — so a re-sweep would rewrite a
    DECIDED item's file back to `pending`. A candidate whose `graduate/...` branch already has an
    audit row of ANY status is left alone; the auditor's verdict stands until a human rejects or
    approves it.
    """
    from holon.execution import workspace
    proposal = scan(k)
    existing = {i.get("branch") for i in workspace.list_merge_audits(k.home.runtime_dir)}
    queued = []
    for cand in proposal["candidates"]:
        branch = f"graduate/{cand['kind']}/{cand['name']}"
        if branch in existing:
            continue
        item = queue(k, cand)
        queued.append(item["id"])
    return {"scanned": len(proposal["scanned_rows"]), "candidates": len(proposal["candidates"]),
            "queued": queued, "already_queued": len(proposal["candidates"]) - len(queued)}

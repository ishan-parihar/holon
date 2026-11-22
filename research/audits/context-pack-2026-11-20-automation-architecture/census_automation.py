#!/usr/bin/env python3
"""Re-derive every figure the round packs, from this checkout, read-only.

Every number in the pack's EVIDENCE section comes from this script, so a reviewer
(or the next round) can re-run it instead of trusting a claim. It writes JSON to
stdout and nothing else; it changes no file.

Run from the repository root:  python3 research/audits/<round>/census_automation.py
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]

AUTOMATION = {
    # the dispatch spine
    "holon/execution/service.py": "tick, dispatch, schedules, post-execute, doctor, heal",
    "holon/execution/work.py": "the work graph, leases, orphans, runs, status changes",
    "holon/execution/schedules.py": "the cron clock, take_due, outcomes",
    "holon/execution/automations.py": "the adopted estate across both tiers",
    "holon/execution/drivers.py": "what actually runs a harness",
    "holon/execution/isolation.py": "the trust boundary: runner, broker, reach",
    "holon/execution/failure.py": "why a run failed, from its own log",
    "holon/execution/grading.py": "the grade floor and the verification class",
    "holon/execution/briefs.py": "the stage brief a body reads",
    "holon/execution/staleness.py": "what went stale",
    "holon/execution/cron.py": "cronline parsing",
    "holon/execution/autonomy.py": "the autonomy policy",
    "holon/execution/policy.py": "run policy helpers",
    "holon/execution/security.py": "the Chair key, employee keys, run tokens",
    "holon/execution/variation/": "the self-evolution branch: Differentia, Assay, gates",
    "holon/integrity/doctor.py": "the self-healing sensor set",
    "holon/integrity/lint.py": "the rubric",
    "holon/integrity/balance.py": "the arbiter",
    "holon/integrity/conformance.py": "adapter conformance",
}


def sh(*argv: str) -> str:
    return subprocess.run(argv, cwd=ROOT, capture_output=True, text=True).stdout


def count_lines(path: Path) -> int:
    try:
        return len(path.read_text(errors="replace").splitlines())
    except OSError:
        return 0


def py_module_lines() -> dict:
    """Authored Python lines by layer. Excludes __pycache__ and vendor."""
    out = {}
    for layer in ("core", "execution", "capabilities", "integrity"):
        d = ROOT / "holon" / layer
        files = [p for p in d.rglob("*.py") if "__pycache__" not in p.parts]
        out[layer] = {
            "files": len(files),
            "lines": sum(count_lines(p) for p in files),
        }
    return out


def tick_sweep() -> dict:
    """What the heartbeat actually sweeps for work that is ready to run.

    The distinction that matters: a `script` lane stage is swept by SQL; an
    `agent` lane stage is reached only through a schedule row.
    """
    src = (ROOT / "holon/execution/service.py").read_text()
    body = src[src.index("def _tick_locked"):]
    body = body[: body.index("\n    def ", 1)]
    return {
        "tick_body_lines": len(body.splitlines()),
        "sql_ready_sweeps": len(re.findall(r"status='ready'", body)),
        "ready_sweeps_by_lane": re.findall(r"status='ready'[^)]*?lane='(\w+)'", body, re.S),
        "dispatch_call_sites": len(re.findall(r"self\.(?:_spawn_)?dispatch\(", body)),
        "schedule_loop": "for s in self.schedules.take_due()" in body,
        "salvage": "self._salvage()" in body,
        "orphans": "self.work.sweep_orphans()" in body,
        "leases": "self.work.sweep_leases()" in body,
        "adopted_reconcile": "automations.reconcile_if_due" in body,
        "writes_liveness_stamp": "last_tick" in body,
    }


def dispatch_sites() -> dict:
    """Every place the kernel can start a run, and which mode it is in."""
    src = (ROOT / "holon/execution/service.py").read_text()
    sites = []
    for m in re.finditer(r"(self\._spawn_dispatch|self\.dispatch)\(", src):
        line = src[: m.start()].count("\n") + 1
        sites.append({"line": line, "call": m.group(1)})
    return sites


def cli_surface() -> dict:
    """The command registry and its actor classes (AGENTS.md law 8)."""
    src = (ROOT / "holon/cli.py").read_text()
    cmds = re.findall(r'@command\(\s*"([^"]+)"\s*,\s*"([^"]+)"', src)
    return {
        "commands": len(cmds),
        "automation_verbs": sorted(
            c for c, _ in cmds
            if c.startswith(("automation", "schedule", "operation", "run", "dispatch", "tick"))
        ),
    }


def doctor_checks() -> dict:
    """The doctor's check ids and their severities, read from the source."""
    src = (ROOT / "holon/integrity/doctor.py").read_text()
    ids = sorted(set(re.findall(r'add\(\s*"(\w+)"\s*,\s*"([a-z_]+\.[a-z_.]+)"', src)))
    sev = {}
    for severity, cid in ids:
        sev.setdefault(severity, []).append(cid)
    return {
        "total": len({c for _, c in ids}),
        "by_severity": {k: len(v) for k, v in sev.items()},
        "ids": {k: sorted(v) for k, v in sev.items()},
    }


def failure_classes() -> dict:
    src = (ROOT / "holon/execution/failure.py").read_text()
    return {
        "signatures": re.findall(r'^\s{4}\("([a-z_]+)", re\.compile', src, re.M),
        "deadline_classes": re.findall(r'"([a-z_]+)"', src[src.index("_DEADLINE"):src.index("_DEADLINE") + 400]),
        "lines": count_lines(ROOT / "holon/execution/failure.py"),
    }


def evolution() -> dict:
    """The self-evolution branch: what it can do and what gates it."""
    d = ROOT / "holon/execution/variation"
    if not d.is_dir():
        return {"present": False}
    files = sorted(p.name for p in d.glob("*.py"))
    src = {p.name: p.read_text() for p in d.glob("*.py")}
    return {
        "present": True,
        "files": files,
        "lines": sum(count_lines(d / f) for f in files),
        "public": sorted(
            n for f in src.values()
            for n in re.findall(r"^def ([a-z_][a-z0-9_]*)\(", f, re.M)
            if not n.startswith("_")
        ),
    }


def tests() -> dict:
    d = ROOT / "tests"
    files = sorted(p.name for p in d.glob("test_*.py"))
    seam = []
    for p in d.glob("test_*.py"):
        text = p.read_text(errors="replace")
        if re.search(r"isolation|broker|_spawn_dispatch|runs_as_agent", text):
            seam.append(p.name)
    return {
        "files": len(files),
        "mentioning_isolation_or_broker": sorted(seam),
        "total": len(files),
    }


def cadence() -> dict:
    """The configured heal cadence, read from the kernel's own defaults."""
    text = (ROOT / "docs/BYLAWS.md").read_text()
    rows = re.findall(r"\| `\[healing\]` \| `([a-z_]+)` \| ([^|]+)\|", text)
    return {k.strip(): v.strip() for k, v in rows}


def main() -> int:
    out = {
        "root": str(ROOT),
        "head": sh("git", "rev-parse", "--short", "HEAD").strip(),
        "dirty_files": len(sh("git", "status", "--porcelain").splitlines()),
        "authored_python": py_module_lines(),
        "tick": tick_sweep(),
        "dispatch_sites": dispatch_sites(),
        "cli": cli_surface(),
        "doctor": doctor_checks(),
        "failure": failure_classes(),
        "evolution": evolution(),
        "tests": tests(),
        "healing_config_keys": cadence(),
    }
    json.dump(out, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
#!/usr/bin/env python3
"""The figures this round packs, re-derivable. Run from the subject repo root.

Every number in EVIDENCE.md comes from here. The population is the AUTHORED surface: files under
`holon/`, `tests/`, `adapters/` and `docs/` that git tracks. Generated residue -- `__pycache__`,
`*.pyc`, the instance home, session transcripts, `docs/RECORDS.md` -- is excluded and the exclusion
is named beside each count, because a count that includes what the system produced by running
measures residue rather than design.
"""
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]


def tracked(*prefixes):
    out = subprocess.run(["git", "ls-files", *prefixes], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.split()
    return [ROOT / p for p in out if (ROOT / p).is_file()]


def py_lines(paths):
    return sum(len(p.read_text(errors="replace").splitlines()) for p in paths)


out = {}

# ── the two drives' modules, by name, with their owners ────────────────────────────────
modules = {
    "holon/integrity/balance.py": "the reading: four measures, none of them a gate",
    "holon/execution/manifest.py": "the Record Manifest: the declaration side",
    "holon/execution/variation.py": "Branch E: the Differentia, the Assay, the three gates",
    "holon/integrity/census.py": "the census: the fact side, repo and instance",
}
out["drive_modules"] = {
    name: {"role": role,
           "lines": py_lines([ROOT / name]) if (ROOT / name).exists() else None}
    for name, role in modules.items()
}

# ── the loops, derived from the registrations rather than restated ─────────────────────
svc = (ROOT / "holon/execution/service.py").read_text()
i = svc.find("def triggers")
j = svc.find("\n    def ", i + 10)
loops = re.findall(r'\("([^"]+)",', svc[i:j])
out["heartbeat_loops"] = {"count": len(loops), "names": loops}

# ── the lint packs, from PACKS ─────────────────────────────────────────────────────────
lint = (ROOT / "holon/integrity/lint.py").read_text()
m = re.search(r"PACKS = \(([^)]*)\)", lint, re.S)
out["lint_packs"] = {"count": len(re.findall(r'"([a-z_]+)"', m.group(1)))} if m else None

# ── the migrations, from the directory ─────────────────────────────────────────────────
mig = sorted(p.name for p in (ROOT / "holon/migrations/work").glob("*.sql"))
out["migrations"] = {"count": len(mig), "newest": mig[-1] if mig else None}

# ── the authored surface, per tree ─────────────────────────────────────────────────────
trees = {
    "kernel": ("holon",),
    "tests": ("tests",),
    "adapters": ("adapters",),
}
surface = {}
for label, prefixes in trees.items():
    files = tracked(*prefixes)
    py = [p for p in files if p.suffix == ".py"]
    surface[label] = {"files": len(files), "python": len(py), "python_lines": py_lines(py)}
out["authored_surface"] = surface
out["exclusions"] = [
    "generated: __pycache__, *.pyc, docs/RECORDS.md, docs/COMMANDS.md",
    "the instance home ($HOLON_HOME): databases, runs, backups",
    "session transcripts and scratch under /tmp",
]

# ── the audit's own findings, and which are closed ─────────────────────────────────────
findings = [
    ("1", "exploration rate double-counted", "closed"),
    ("2", "graft undo recorded after the files", "closed"),
    ("3", "two shortfalls slug to one playbook", "closed"),
    ("4", "expiry reversible only from Python", "closed"),
    ("5", "redundant open_row query", "closed"),
    ("6", "manifest.census uncalled; census.brief duplicated", "closed"),
    ("7", "docstring said eleven loops, fifteen registered", "closed"),
    ("8", "Branch E armed but never run in production", "open"),
    ("9", "graft reset the playbook version", "closed"),
    ("10", "census cost 1.33s vs 0.18s", "closed-by-guard"),
]
out["audit_findings"] = [{"n": n, "finding": f, "state": s} for n, f, s in findings]
out["audit_findings_closed"] = sum(1 for _, _, s in findings if s.startswith("closed"))
out["audit_findings_total"] = len(findings)

# ── the reversibility probes, re-run rather than asserted ──────────────────────────────
probes = {}
var = (ROOT / "holon/execution/variation.py").read_text()
probes["undo_row_precedes_file_write"] = (
    var.index("INSERT OR REPLACE INTO variation_graft_files") < var.index("playbooks.write(lib,"))
probes["collision_refused"] = "raise GraftCollision(" in var
probes["version_follows_previous"] = "_existing_version(root) + 1" in var
bal = (ROOT / "holon/integrity/balance.py").read_text()
probes["one_part_per_source"] = bal.count("_variations_opened(k, since)") == 1
cli = (ROOT / "holon/cli.py").read_text()
probes["restore_door"] = "def cmd_memory_restore" in cli
probes["census_has_a_reader"] = "manifest.census(k)" in cli
out["reversibility_probes"] = probes

print(json.dumps(out, indent=2, sort_keys=True))

"""`cap graduate`'s scan, kernel-side (2026-12-08, proactive efficiency wave).

NOTE (Sprint 5, Task 5.1): despite the name this is NOT the agentic->script
crystallization engine. It graduates department-tailored *capabilities*
(skills, unit manifests, scripts, automations) into the universal kernel via
the merge-audit queue. The canonical Evidence-Gated Crystallization Engine —
fixture replay, shadow parity, lane flip, EA re-sign, rollback — lives in
`holon.planes.evolution.crystallize` and there is zero duplicated trial logic
here to unify. This module is kept as-is until the Sprint-8 surface cleanup;
new crystallization work must go through `planes.evolution.crystallize`.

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
    gov = (getattr(k, "config", None) or {}).get("governance") or {}
    # The admission bar the auditor re-applies (`[governance] graduate_*`): a candidate queues
    # only when it could survive the audit — enough runs, cross-department reuse OR proven
    # recurring stability, and a clean scrub. Queueing noise the auditor must reject wastes the
    # queue the Chair reads.
    min_runs = int(gov.get("graduate_min_runs") or 3)
    min_reuse = int(gov.get("graduate_min_reuse") or 2)
    recurring = int(gov.get("graduate_recurring_runs") or 50)
    candidates, rejected = [], []
    for r in rows:
        runs = tel.get(r["name"], 0)
        r["runs"] = runs
        # reuse*2 + files + log(runs) - blockers; no telemetry -> not a candidate (OPEN-5)
        r["score"] = (r["reuse"] * 2 + (2 if r["files"] else 0)
                      + (int(math.log2(runs + 1)) if runs else 0)
                      - (10 if r["blockers"] else 0))
        r.pop("_text", None)
        if (r["portable"] and r["score"] > 0 and runs >= min_runs
                and (r["reuse"] >= min_reuse or runs >= recurring)):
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


# ── The autonomous merge-audit auditor ────────────────────────────────────────
# A graduation review has no branch to land (`workspace.decide_merge_audit` records the
# verdict only), so the auditor's job is the verdict plus — for skills proven across
# departments — the file-level promotion into the org-wide `skills/<name>/` layer, which
# is instance-local, reversible, and the loader's own third tier.

# Surfaces a graduation may never auto-approve: a proposal into the kernel's own
# execution/security/integrity/vendor/cli trees is a Chair call even when the scrub is
# clean. Capability surfaces (skills, unit manifests, department scripts) are not here.
_KERNEL_CORE = ("holon/core/", "holon/execution/", "holon/integrity/", "holon/security/",
                "holon/mcp", "holon/vendor/", "holon/cli/", "holon/capabilities/memory",
                "holon/capabilities/security", "holon/capabilities/context")


def _current_text(home: Path, cand: dict) -> str | None:
    """The candidate's CURRENT bytes, re-read at audit time (it may have drifted since queueing)."""
    kind, name = cand.get("kind"), str(cand.get("name") or "")
    try:
        if kind == "skill":
            files = [p for p in (home / "skills").glob(f"@*/{name}/**/*") if p.is_file()]
            return "\n".join(p.read_text(errors="replace") for p in files) if files else None
        if kind == "unit":
            p = home / "bylaws" / "units" / f"{name}.toml"
            return p.read_text(errors="replace") if p.is_file() else None
        if kind == "script":
            dept, _, stem = name.partition("/")
            p = home / "departments" / dept / "scripts" / f"{stem}.py"
            return p.read_text(errors="replace") if p.is_file() else None
        if kind == "automation":
            return json.dumps(cand, default=str)
    except OSError:
        return None
    return None


def _promote_skill(home: Path, cand: dict) -> dict:
    """Copy each `@dept/<name>` layer into the org-wide `skills/<name>/` layer.

    The copy is a plain directory tree — rollback is removing it, and the department
    layers it was merged from are never touched. A pre-existing org-wide layer is a
    conflict the auditor holds rather than overwrites; post-promotion smoke is that a
    `SKILL.md` resolves inside the new layer.
    """
    import shutil
    name = str(cand.get("name") or "")
    srcs = sorted((home / "skills").glob(f"@*/{name}"))
    dest = home / "skills" / name
    if not srcs:
        return {"promoted": False, "reason": "no department layers found"}
    if dest.exists():
        return {"promoted": False, "reason": "org-wide layer already exists (conflict — held)"}
    try:
        for s in srcs:
            for f in sorted(s.rglob("*")):
                if f.is_file():
                    rel = f.relative_to(s)
                    (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                    (dest / rel).write_bytes(f.read_bytes())
    except OSError as e:
        shutil.rmtree(dest, ignore_errors=True)
        return {"promoted": False, "reason": f"copy failed, rolled back: {e}"}
    if not any(dest.rglob("SKILL.md")):
        shutil.rmtree(dest, ignore_errors=True)
        return {"promoted": False, "reason": "no SKILL.md after copy, rolled back"}
    return {"promoted": True, "to": f"skills/{name}", "layers": len(srcs)}


# ── The crystallization gate (W3-B.5 / C-12) ────────────────────────────────
# `cap graduate` promotes department capabilities into wider layers; for the
# EXECUTABLE kinds (a script, an automation) that promotion is exactly the
# agentic->deterministic substitution `planes.evolution.crystallize` exists to
# gate behind fixture replay and shadow parity. Approving one here without
# that proof is the bypass C-12 named: the merge-audit verdict used to be the
# only check, and it never asked whether the artifact had ever been shown
# equivalent to the agent it replaces.
#
# The gate therefore applies to `script` and `automation` candidates only.
# Skills and unit manifests carry no executable lane to flip — they are
# reviewed content, and `_KERNEL_CORE` still holds every proposal that would
# land in the kernel's own trees for a Chair call.
#
# Three answers: a matching trial that reached `graduated` (replay AND shadow
# parity passed — the engine's own bar), an explicit `force_override_reason`
# on the audit item or candidate (recorded as a Chair/HOD audit event, never
# silent), or `hold` — the item stays pending for a person. A lazy import keeps
# the DAG clean: `planes.evolution.crystallize` reaches only `core`, so this
# edge cannot cycle, and `planes` is unranked in `integrity/imports.py`.
_CRYSTALLIZE_GATED_KINDS = {"script", "automation"}
_CRYSTALLIZE_PASSED = {"graduated"}   # lifecycle_stage promoted_script_lane / ea_resign_pending


def _trial_matches(trial: dict, cand: dict) -> bool:
    """Does this crystallization trial cover this graduation candidate?

    The trial names a `script_path`; the candidate names a capability. The join
    is deliberately conservative — a script candidate matches on its file stem,
    an automation on its name appearing in the trial's repo/process/script —
    because a false match would let an unproven artifact inherit another
    process's parity evidence.
    """
    script_path = str(trial.get("script_path") or "")
    stem = Path(script_path).stem
    name = str(cand.get("name") or "")
    kind = cand.get("kind")
    if kind == "script":
        cand_stem = name.rpartition("/")[2] or name
        return bool(stem) and stem == cand_stem
    if kind == "automation":
        return bool(name) and (name in script_path or name in str(trial.get("process_id") or ""))
    return False


def _crystallize_gate(k, item: dict, cand: dict) -> tuple[str, str]:
    """(verdict, reason) for one approve-bound graduation candidate.

    verdict is "exempt" (kind carries no executable lane), "pass" (a matching
    trial graduated through the engine), "override" (explicit reason supplied),
    or "hold" (neither — the item waits for a person rather than slipping past
    the gates silently).
    """
    if cand.get("kind") not in _CRYSTALLIZE_GATED_KINDS:
        return "exempt", ""
    override = str(item.get("force_override_reason")
                   or cand.get("force_override_reason") or "").strip()
    try:
        from holon.planes.evolution import crystallize
        trials = crystallize.list_trials(crystallize.default_crystallize_db_path(k.home.root))
    except Exception as e:
        # The gate cannot be evaluated: fail CLOSED. An unreadable trial store is
        # not evidence of parity, and "we could not check" must not read as "checked".
        if override:
            return "override", f"trial store unreadable ({type(e).__name__}); override: {override}"
        return "hold", (f"crystallize trial store unreadable ({type(e).__name__}) "
                        f"and no force_override_reason — Chair call")
    matches = [t for t in trials if _trial_matches(t, cand)]
    passed = [t for t in matches if str(t.get("status")) in _CRYSTALLIZE_PASSED]
    if passed:
        return "pass", (f"crystallize trial {passed[0].get('id')} graduated "
                        f"(replay+shadow parity on record)")
    if matches:
        state = ", ".join(sorted({str(t.get("status")) for t in matches}))
        detail = f"matching trial(s) exist but none graduated (status: {state})"
    else:
        detail = "no crystallization trial covers this candidate"
    if override:
        return "override", f"{detail}; force_override_reason: {override}"
    return "hold", f"{detail} and no force_override_reason — Chair call"


def _graduation_verdict(k, cand: dict, *, min_runs: int, min_score: float,
                        recurring_runs: int, min_reuse: int) -> tuple[str, str]:
    """approve / reject / hold for one pending graduation item, deterministically."""
    kind, name = cand.get("kind"), str(cand.get("name") or "?")
    proposed = str(cand.get("proposed") or "")
    if any(proposed.startswith(p) for p in _KERNEL_CORE):
        return "hold", f"kernel-core surface {proposed} — Chair call"
    text = _current_text(k.home.root, cand)
    if text is None:
        return "reject", f"{kind}:{name} source artifact no longer exists"
    # The same pipeline `scan` runs: parametrize host paths FIRST, then scrub what
    # survives. Scrubbing the raw bytes would reject every candidate that legitimately
    # carries the instance's own paths — which is nearly all of them.
    text, _ = _parametrize_paths(text, k.home.root)
    blockers = _scrub_clean(text)
    if blockers:
        return "reject", f"{kind}:{name} scrub regression: {'; '.join(blockers)}"
    if not cand.get("portable"):
        return "reject", f"{kind}:{name} was not portable at queue time"
    runs, score = int(cand.get("runs") or 0), float(cand.get("score") or 0)
    reuse = int(cand.get("reuse") or 0)
    if runs < min_runs:
        return "reject", f"{kind}:{name} runs {runs} < {min_runs}"
    if score < min_score:
        return "reject", f"{kind}:{name} score {score:.0f} < {min_score}"
    if reuse < min_reuse and runs < recurring_runs:
        return "reject", (f"{kind}:{name} single-scope (reuse={reuse}) and runs {runs} "
                          f"< recurring bar {recurring_runs}")
    return "approve", (f"{kind}:{name} runs={runs} score={score:.0f} reuse={reuse} "
                       f"— admission bar met")


def audit(k) -> dict:
    """Sweep pending `kind: graduation` merge-audits and decide them autonomously.

    Deterministic conformance only — the source must still exist, still scrub clean,
    and still clear the `[governance] graduate_*` bar. Verified cross-department skills
    are promoted into the org-wide layer before the verdict lands; units and scripts get
    the verdict only (their promotion is a distribution release, a separate act). Kernel-
    core proposals and org-wide-layer conflicts stay pending for the Chair.
    """
    from holon.execution import workspace
    gov = (getattr(k, "config", None) or {}).get("governance") or {}
    min_runs = int(gov.get("graduate_min_runs") or 3)
    min_score = float(gov.get("graduate_min_score") or 8)
    recurring_runs = int(gov.get("graduate_recurring_runs") or 50)
    min_reuse = int(gov.get("graduate_min_reuse") or 2)
    out: dict = {"approved": [], "rejected": [], "held": [], "promoted": []}
    home = k.home.root
    for item in workspace.list_merge_audits(k.home.runtime_dir):
        if item.get("status") != "pending" or item.get("kind") != "graduation":
            continue
        cand = item.get("candidate") or {}
        verdict, why = _graduation_verdict(k, cand, min_runs=min_runs, min_score=min_score,
                                           recurring_runs=recurring_runs, min_reuse=min_reuse)
        label = f"{cand.get('kind')}:{cand.get('name')}"
        if verdict == "hold":
            out["held"].append({"id": item["id"], "candidate": label, "reason": why})
            continue
        if verdict == "reject":
            workspace.decide_merge_audit(k.home.runtime_dir, item["id"], approve=False,
                                         actor="auditor:graduation", note=why)
            out["rejected"].append({"id": item["id"], "candidate": label, "reason": why})
            continue
        # C-12: an approve-bound EXECUTABLE candidate must not slip past the
        # crystallization engine's replay/shadow gates silently. The gate runs
        # after the admission verdict so a reject never pays for a trial lookup.
        gate, gate_why = _crystallize_gate(k, item, cand)
        if gate == "hold":
            out["held"].append({"id": item["id"], "candidate": label,
                                "reason": f"{why}; {gate_why}"})
            continue
        if gate == "override":
            # The override is a governance act, so it lands on the hash-chained
            # record — an approval that bypassed the gates must never read as one
            # that passed them.
            try:
                k.work._event("merge_audit", item["id"], None, "gate:override",
                              f"{label}: {gate_why}", actor="auditor:graduation")
            except Exception:
                pass
        if gate in ("pass", "override"):
            # The verdict note carries the gate's answer either way: "passed via
            # trial X" and "approved despite no trial, because <reason>" are both
            # provenance a reader of the queue needs.
            why = f"{why}; {gate_why}"
        promo: dict = {}
        if cand.get("kind") == "skill" and int(cand.get("reuse") or 0) >= min_reuse:
            promo = _promote_skill(home, cand)
            if not promo.get("promoted") and "conflict" in str(promo.get("reason")):
                out["held"].append({"id": item["id"], "candidate": label,
                                    "reason": promo["reason"]})
                continue
        workspace.decide_merge_audit(k.home.runtime_dir, item["id"], approve=True,
                                     actor="auditor:graduation",
                                     note=f"{why}; promotion={promo or 'verdict-only'}")
        rec = {"id": item["id"], "candidate": label}
        out["approved"].append(rec)
        if promo.get("promoted"):
            rec["promoted_to"] = promo["to"]
            out["promoted"].append(rec)
    return out

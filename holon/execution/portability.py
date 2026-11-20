"""G12: the department archive — export a department, import it elsewhere.

There was no way to move a department, so every venture department was onboarded by
hand: a wave was per-pool toil instead of one command. The archive makes a wave
configuration.

**What the archive carries**: the department's profile and slots; its employees'
records (never their keys); its scope roots; its smoke checks; its secrets bindings
as **paths**; its operations with their playbooks; its knowledge-base bindings.

**What it never carries**: a secret value, and an approval. The secrets are paths to
0600 key files, exactly as `holon backup` does — a department archive travels, so a
key inside it would travel too. And an imported operation lands **unapproved**: an
import is not an approval, and an operation that reached the schedule unapproved would be
the outside-reach import the kernel deliberately disables.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

from holon.core import db
from holon.core.db import now

MANIFEST = "department.json"


def _sha(p: Path) -> str:
    # plan §15 X2: `db.file_checksum` is the one implementation. The local name stays because it is
    # the module's own vocabulary for "this file's digest" and three call sites use it.
    return db.file_checksum(p)


def _portable_workdir(path: str | None) -> str | None:
    """What an archive may say about an operation's working directory.

    A workdir is where THIS machine kept the work. Copying it into an archive publishes one
    operator's filesystem layout to every machine the archive reaches — measured 2026-10-21,
    where a live instance's operation named another harness's dead session scratch directory and the
    export carried it verbatim. The archive keeps the *fact* ("a workdir was set") so a reader
    need not guess, and leaves the path where it belongs: with the machine that has it.
    """
    return "(set on the source instance)" if path else None


def export_department(k, dept_id: str, dest: str) -> dict:
    """Write one department's archive: its shape, its people, its operations, its reach.

    `dest` is a directory; the archive is `dest/<slug>-<timestamp>/`.
    """
    dept = k.org.dept(dept_id)
    slug = dept["slug"]
    out = Path(dest).expanduser().resolve() / f"{slug}-{now()[:19].replace(':', '').replace('-', '')}"
    out.mkdir(parents=True)

    employees = []
    for e in k.org.employees(dept_id):
        employees.append({"name": e["name"], "title": e["title"], "roles": list(e["roles"] or ""),
                          "driver": e["driver"], "job_description": e["job_description"],
                          "reports_to": (k.org.employee(e["reports_to"])["name"]
                                         if e.get("reports_to") else None),
                          "status": e["status"], "reason": e.get("reason") or ""})
    # the employees' keys are NEVER carried: only their hashes live here, and a hash in
    # an archive that travels is a credential that travels.

    # the scope roots and the smoke checks, from the instance's own config
    scope = (k.config.get("scope") or {}).get("dept", {}).get(slug) or {}
    smoke = (k.config.get("smoke") or {}).get("dept", {}).get(slug) or {}
    # the secrets bindings: PATHS, never values
    secrets = (k.config.get("secrets") or {}).get("dept", {}).get(slug) or {}

    operations = []
    for r in k.operations():
        plan = k.work.get(r["plan"])
        work = k.work.get(plan["parent_id"])
        if work.get("dept_id") != dept_id:
            continue
        body = (k.work.output(plan["id"]) or {"body": {}})["body"]
        operations.append({"title": r["title"], "cron": r["cron"], "lane": r["lane"],
                         "command": body.get("command"), "rubric": body.get("rubric") or [],
                         "intent": work["intent"], "acceptance": work.get("acceptance"),
                         # A working directory is a machine fact, not a department fact.
                         # Measured 2026-10-21: the live instance carries one operation whose
                         # workdir is another harness's dead session scratch directory, and the
                         # export copied it verbatim — so an operator's private path became the
                         # imported operation's workdir on a machine the operator never ran it on.
                         # The archive records only whether one was set; the path stays with the
                         # machine that has it, and the import leaves it for the Chair to set.
                         "workdir": _portable_workdir(work.get("workdir")),
                         "playbook": body.get("playbook")})

    kb = []
    try:
        from holon.capabilities import kb as kbcap
        for slug_, entry in (kbcap._registry(k.home) or {}).items():
            if entry.get("dept") == slug:
                kb.append({"slug": slug_, "blueprint": entry.get("blueprint")})
    except Exception:
        pass  # the KB registry is optional; a department without one is still exportable

    manifest = {
        "dept": {"slug": slug, "name": dept["name"], "mission": dept.get("mission"),
                 "profile": dept.get("profile"), "bylaws": dept.get("bylaws")},
        "employees": employees,
        "operations": operations,
        "scope": scope,
        "smoke": smoke,
        "secrets": dict(secrets),      # paths, never values
        "kb": kb,
        "created_at": now(),
        "instance_id": k.auth.instance_id,
    }
    (out / MANIFEST).write_text(json.dumps(manifest, indent=2, default=str))
    files = {str(p.relative_to(out)): _sha(p) for p in sorted(out.rglob("*")) if p.is_file()}
    (out / "checksums.json").write_text(json.dumps({"files": files}, indent=2))
    return {"path": str(out), "dept": slug, "employees": len(employees), "operations": len(operations)}


def import_department(k, archive: str) -> dict:
    """Create a department from an archive.

    Additive: a department that already exists is refused — changing one is the
    Chair's, not the archive's. Every operation lands **unapproved**; the Chair approves
    each one, as with any other operation.
    """
    src = Path(archive).expanduser().resolve()
    manifest_path = src / MANIFEST
    if not manifest_path.exists():
        raise ValueError(f"{src} is not a department archive (no {MANIFEST})")
    # Verify BEFORE anything is created: an import that half-applies a damaged archive is
    # worse than one that refuses it. The archive carries its own checksums (the export
    # writes them), and this is the line that reads them.
    verify_archive(str(src), refuse=True)
    manifest = json.loads(manifest_path.read_text())
    d = manifest["dept"]
    slug = d["slug"]
    if any(x["slug"] == slug for x in k.org.depts()):
        raise ValueError(f"department {slug} already exists; an import does not replace one")

    # the department itself, with its profile
    from holon.execution import bylaws
    profile = bylaws.load_profile(d.get("profile") or "light", k.home)
    k.org.create_dept(slug, d["name"], d.get("mission") or "", profile=profile)

    # its people, by role (the head first, so the others have a manager)
    employees = sorted(manifest.get("employees") or [],
                        key=lambda e: 0 if "head" in (e.get("roles") or []) else 1)
    hired = 0
    for e in employees:
        try:
            k.org.hire(name=e["name"], title=e.get("title") or "", dept=slug,
                       job_description=e.get("job_description") or "", driver=e.get("driver") or "fake",
                       reason=e.get("reason") or "imported", roles=list(e.get("roles") or []),
                       status=e.get("status") or "active", restore=True)
            hired += 1
        except (LookupError, ValueError):
            continue  # a slot the profile has no room for is the Chair's to widen

    # its operations, each as a proposal for the Chair's approval
    made, skipped = 0, []
    for r in manifest.get("operations") or []:
        try:
            k.add_operation(r["title"], r.get("intent") or r["title"], dept=slug, cron=r.get("cron"),
                          command=r.get("command"), rubric=r.get("rubric") or None,
                          # the archive names the workdir as a fact, never as a path: the
                          # directory belonged to the exporting machine
                          workdir=None, strict=False, imported=True)
            made += 1
        except (ValueError, LookupError) as e:
            # Named, not swallowed. The venture import had the same silent `continue` and lost an
            # entire pool with no record; a department archive that drops an operation and says
            # nothing is the same failure in a different command.
            skipped.append({"title": r.get("title"), "reason": str(e)})

    summary = {"dept": slug, "employees": hired, "operations": made, "skipped": skipped,
               "kb": [x["slug"] for x in manifest.get("kb") or []], "approved": 0,
               "note": "every imported operation is unapproved: an import is not an approval"}

    # its reach and its checks, into the instance's config
    scope = manifest.get("scope") or {}
    smoke = manifest.get("smoke") or {}
    secrets = manifest.get("secrets") or {}
    if scope or smoke or secrets:
        text = k.home.config_file.read_text() if k.home.config_file.exists() else ""
        add = []
        if scope:
            add.append(f"\n[scope.dept.{slug}]\nroots = {json.dumps(scope.get('roots') or [])}\n"
                       f"commands = {json.dumps(scope.get('commands') or [])}\n"
                       f"act_commands = {json.dumps(scope.get('act_commands') or [])}")
        if smoke:
            add.append(f"\n[smoke.dept.{slug}]")
            for c in smoke.get("checks") or []:
                add.append(f"\n[[smoke.dept.{slug}.checks]]\nname = {json.dumps(c.get('name', ''))}\n"
                           f"cmd = {json.dumps(c.get('cmd', ''))}\n"
                           f"critical = {'true' if c.get('critical') else 'false'}\n"
                           f"reason = {json.dumps(c.get('reason', ''))}")
        if secrets:
            add.append(f"\n[secrets.dept.{slug}]")
            for var, path in secrets.items():
                add.append(f"\n{var} = {json.dumps(path)}")   # the path, never the value
        k.home.config_file.write_text(text.rstrip() + "\n" + "\n".join(add) + "\n")

    return summary


def verify_archive(archive: str, refuse: bool = False) -> dict:
    """The archive's checksums, so a reader can tell whether it is intact.

    This is what reads the `checksums.json` the export writes. Before this, the file was a
    promise nothing kept: the reader existed and no line called it, so a tampered archive
    imported silently -- a department whose manifest had been edited landed as if it were
    the one that was exported.

    With `refuse=True` a corrupt archive is refused BY NAME instead of reported. The
    import uses that: it verifies BEFORE it creates anything, because an import that
    half-applies a damaged archive is worse than one that refuses it.

    A missing `checksums.json` is not a corrupt archive: an archive written by hand (or by
    an older kernel) has none, and refusing it would refuse a legitimate import. It is
    accepted, and `verified` says the reader did not check."""
    src = Path(archive).expanduser().resolve()
    sums_file = src / "checksums.json"
    if not sums_file.exists():
        return {"path": str(src), "files": 0, "corrupt": [], "verified": False}
    try:
        sums = json.loads(sums_file.read_text())["files"]
    except (OSError, ValueError, KeyError) as e:
        raise ValueError(f"{src} has an unreadable checksums.json ({e}): an archive whose "
                         "integrity cannot be checked is refused, not imported") from e
    bad = [f for f, h in sums.items() if not (src / f).exists() or _sha(src / f) != h]
    if bad and refuse:
        raise ValueError(f"{src} is corrupt: {len(bad)} file(s) do not match their checksums "
                         f"({', '.join(bad[:5])}) -- the archive was changed after it was exported")
    return {"path": str(src), "files": len(sums), "corrupt": bad, "verified": True}

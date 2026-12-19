#!/usr/bin/env python3
"""Read-only Phase 7 Cutover Preflight Verifier (`GO` / `NO-GO`).

Strictly read-only: NEVER writes to target `$HOLON_HOME`, NEVER opens or reads
key bytes (uses `stat()` permissions only!), and NEVER mutates any git repo.

Usage:
    python3 tools/phase7_cutover_check.py --home ~/holon [--kernel-repo .] [--key-file ~/.config/holon/chair.key] [--format text|json]
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import stat
import sys
from pathlib import Path
from typing import Any

# Ensure checkout root is importable when invoked as a script.
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))


def _check(name: str, status: str, detail: str, remediation: str = "") -> dict[str, Any]:
    row = {"check": name, "status": status, "detail": detail}
    if remediation:
        row["remediation"] = remediation
    return row


def _check_disk(home: Path) -> dict[str, Any]:
    target = home if home.exists() else home.parent
    while not target.exists() and target != target.parent:
        target = target.parent
    try:
        usage = shutil.disk_usage(str(target))
        free_pct = round((usage.free / usage.total) * 100.0, 2) if usage.total else 0.0
    except OSError as exc:
        return _check("disk.free", "FAIL", f"unable to inspect disk usage: {exc}",
                      "Check filesystem mount for $HOLON_HOME.")
    if free_pct >= 15.0:
        return _check("disk.free", "PASS", f"{free_pct}% free")
    if free_pct >= 10.0:
        return _check("disk.free", "WARN", f"{free_pct}% free (between 10% and 15%)",
                      "Prune old backups under backups/ and offload heavy media to var/media/.")
    return _check("disk.free", "FAIL", f"{free_pct}% free (< 10% threshold)",
                  "Free space immediately (prune old backups and offload media) before cutover.")


def _collect_repos(home: Path) -> list[tuple[str, Path]]:
    from holon.core.topology import TopologyPaths
    tp = TopologyPaths(home)
    out: list[tuple[str, Path]] = []
    if tp.holding.is_dir():
        out.append(("holding", tp.holding))
    for grp, base in (("venture", tp.ventures), ("service", tp.services), ("plugin", tp.plugins)):
        if base.is_dir():
            for d in sorted(base.iterdir()):
                if d.is_dir() and not d.name.startswith("."):
                    out.append((grp, d))
    return out


def _is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def _check_chair_key(home: Path, key_path: Path, repos: list[tuple[str, Path]]) -> dict[str, Any]:
    """`stat()` ONLY — NEVER open or read key contents."""
    try:
        st = os.stat(str(key_path))
    except FileNotFoundError:
        return _check("security.chair_key", "FAIL", f"missing key file: {key_path}",
                      "Create out-of-repo key with `head -c 32 /dev/urandom > ~/.config/holon/chair.key && chmod 600 ~/.config/holon/chair.key`.")
    except OSError as exc:
        return _check("security.chair_key", "FAIL", f"cannot stat key file {key_path}: {exc}",
                      "Verify parent directory permissions.")

    mode = stat.S_IMODE(st.st_mode)
    if mode not in (0o600, 0o400):
        return _check("security.chair_key", "FAIL",
                      f"insecure key permissions {oct(mode)} on {key_path} (require 0600 or 0400)",
                      f"chmod 600 {key_path}")

    for _grp, rdir in repos:
        if _is_inside(key_path, rdir):
            return _check("security.chair_key", "FAIL",
                          f"chair key {key_path} is inside git repo {rdir}",
                          "Move key outside all git repositories (e.g. ~/.config/holon/chair.key).")
    if _is_inside(key_path, home):
        return _check("security.chair_key", "FAIL",
                      f"chair key {key_path} is inside $HOLON_HOME ({home})",
                      "Move key outside $HOLON_HOME (e.g. ~/.config/holon/chair.key).")
    return _check("security.chair_key", "PASS", f"present outside repos with mode {oct(mode)}")


def _check_repos(repos: list[tuple[str, Path]], max_blob_mb: float) -> list[dict[str, Any]]:
    from holon.planes.platform.git_sync import repo_status

    checks: list[dict[str, Any]] = []
    if not repos:
        return [_check("repos.topology", "FAIL", "no holding/ventures/services/plugins repos found",
                       "Run `tools/phase2_migrate_topology.py --target <v2> --apply` first.")]

    for grp, rdir in repos:
        label = f"repo.{grp}.{rdir.name}"
        if not (rdir / ".git").exists():
            checks.append(_check(label, "FAIL", f"missing .git/ in {rdir}",
                                 f"git -C {rdir} init && review .gitignore"))
            continue
        gi = rdir / ".gitignore"
        if not gi.is_file():
            checks.append(_check(label, "FAIL", f"missing .gitignore in {rdir}",
                                 "Add canonical .gitignore excluding var/ and *.db*."))
            continue
        try:
            gi_text = gi.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            checks.append(_check(label, "FAIL", f"unreadable .gitignore: {exc}"))
            continue
        if "var/" not in gi_text or "*.db" not in gi_text:
            checks.append(_check(label, "FAIL",
                                 f".gitignore in {rdir} must exclude var/ and *.db*",
                                 f"Update {gi} to include `var/` and `*.db*`."))
            continue
        st = repo_status(rdir, max_git_blob_mb=max_blob_mb)
        secrets = list(st.get("secret_hits") or [])
        blobs = list(st.get("oversized_blobs") or [])
        if secrets:
            checks.append(_check(label, "FAIL",
                                 f"{len(secrets)} secret hit(s): {secrets[:3]}",
                                 "Remove/rotate secrets outside git before committing."))
            continue
        if blobs:
            checks.append(_check(label, "FAIL",
                                 f"{len(blobs)} oversized blob(s) > {max_blob_mb}MB",
                                 "Move heavy media into var/media/<slug>/."))
            continue
        checks.append(_check(label, "PASS", "git OK, .gitignore OK, 0 secrets, 0 oversized blobs"))
    return checks


def _check_shards(home: Path) -> list[dict[str, Any]]:
    from holon.core.topology import TopologyPaths
    tp = TopologyPaths(home)
    shard_paths: list[Path] = []
    if tp.holding_db.is_file():
        shard_paths.append(tp.holding_db)
    if tp.telemetry_db.is_file():
        shard_paths.append(tp.telemetry_db)
    vdir = tp.db_dir / "ventures"
    if vdir.is_dir():
        shard_paths.extend(sorted(vdir.glob("*.db")))
    if not shard_paths:
        return [_check("db.shards", "FAIL", "no v2 shard DBs found (holding.db / telemetry.db / ventures/*.db)",
                       "Stage v2 DB shards via `tools/phase2_migrate_topology.py --apply`.")]
    checks: list[dict[str, Any]] = []
    for sp in shard_paths:
        label = f"db.{sp.name}"
        conn = None
        try:
            conn = sqlite3.connect(f"file:{sp}?mode=ro", uri=True, timeout=5.0)
            qc = str(conn.execute("PRAGMA quick_check").fetchone()[0]).lower()
            jm = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
            sync = int(conn.execute("PRAGMA synchronous").fetchone()[0])
            bt = int(conn.execute("PRAGMA busy_timeout").fetchone()[0])
        except sqlite3.Error as exc:
            checks.append(_check(label, "FAIL", f"SQLite read error: {exc}",
                                 "Inspect/repair shard from verified backup."))
            continue
        finally:
            if conn is not None:
                conn.close()
        probs = []
        if qc != "ok":
            probs.append(f"quick_check={qc}")
        if jm != "wal":
            probs.append(f"journal_mode={jm} (want wal)")
        if sync != 2:
            probs.append(f"synchronous={sync} (want 2/FULL)")
        if bt < 30000:
            probs.append(f"busy_timeout={bt} (note: connection-local pragma; expected >=30000 when opened via kernel)")
        # Note: busy_timeout is per-connection in SQLite; flag FAIL only on integrity/wal/sync.
        hard_fail = qc != "ok" or jm != "wal" or sync != 2
        if hard_fail:
            checks.append(_check(label, "FAIL", "; ".join(probs),
                                 "Open/checkpoint shard with `PRAGMA journal_mode=WAL; PRAGMA synchronous=FULL;`."))
        else:
            checks.append(_check(label, "PASS", f"quick_check=ok, wal, synchronous=FULL (2)"))
    return checks


def _check_imports(kernel_repo: Path) -> dict[str, Any]:
    pkg_dir = kernel_repo / "holon"
    if not pkg_dir.is_dir():
        return _check("kernel.imports", "FAIL", f"holon package not found at {pkg_dir}")
    try:
        from holon.integrity import imports as _imp
        sccs = _imp.runtime_sccs(pkg_dir)
        findings = _imp.findings() if pkg_dir.resolve() == (_ROOT / "holon").resolve() else []
    except Exception as exc:
        return _check("kernel.imports", "FAIL", f"import check error: {exc}")
    if sccs or findings:
        return _check("kernel.imports", "FAIL", f"sccs={sccs} findings={findings}",
                      "Restore acyclic DAG before cutover.")
    return _check("kernel.imports", "PASS", "runtime_sccs=[], findings=[]")


def _check_dry_run_reads(home: Path) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    # graph validate
    try:
        from holon.graph.loader import load_workspace_graph
        from holon.graph.validator import validate_workspace
        g = load_workspace_graph(home)
        r = validate_workspace(g)
        checks.append(_check("read.graph_validate", "PASS", f"{len(r.findings)} finding(s)"))
    except Exception as exc:
        checks.append(_check("read.graph_validate", "FAIL", f"{type(exc).__name__}: {exc}"))
    # permit audit
    try:
        from holon.planes.governance.contract_audit import audit_workspace_contracts
        ar = audit_workspace_contracts(home)
        checks.append(_check("read.permit_audit", "PASS", f"{len(ar.findings)} finding(s)"))
    except Exception as exc:
        checks.append(_check("read.permit_audit", "FAIL", f"{type(exc).__name__}: {exc}"))
    # janitor scan
    try:
        from holon.planes.platform.janitor import scan_workspace
        jp = scan_workspace(home)
        checks.append(_check("read.janitor_scan", "PASS", f"{len(jp.findings)} drift item(s)"))
    except Exception as exc:
        checks.append(_check("read.janitor_scan", "FAIL", f"{type(exc).__name__}: {exc}"))
    # evolve status
    try:
        from holon.ux.views import evolution_and_leverage
        ev = evolution_and_leverage(home)
        checks.append(_check("read.evolve_status", "PASS",
                             f"open_incidents={ev['immune']['open_count']} due={ev['evolution']['due_count']}"))
    except Exception as exc:
        checks.append(_check("read.evolve_status", "FAIL", f"{type(exc).__name__}: {exc}"))
    # harness status
    try:
        from holon.planes.platform.harnesses import probe_harnesses
        hs = probe_harnesses(timeout_s=2.0)
        installed = sum(1 for h in hs if h.get("installed"))
        checks.append(_check("read.harness_status", "PASS", f"{installed}/{len(hs)} harnesses installed"))
    except Exception as exc:
        checks.append(_check("read.harness_status", "FAIL", f"{type(exc).__name__}: {exc}"))
    return checks


def run_cutover_check(
    home: Path,
    *,
    kernel_repo: Path | None = None,
    key_file: Path | None = None,
    max_blob_mb: float = 5.0,
) -> dict[str, Any]:
    from holon.core.topology import layout_mode

    home = home.expanduser()
    krepo = (kernel_repo or _ROOT).expanduser()
    kfile = (key_file or (Path.home() / ".config" / "holon" / "chair.key")).expanduser()
    mode = layout_mode(home)

    checks: list[dict[str, Any]] = []
    checks.append(_check("layout.mode", "PASS" if mode == "multi_repo" else "FAIL",
                         f"layout_mode={mode}",
                         "" if mode == "multi_repo" else "Stage multi-repo workspace via `tools/phase2_migrate_topology.py --target ~/holon-v2 --apply`."))
    checks.append(_check_disk(home))
    repos = _collect_repos(home) if mode == "multi_repo" else []
    checks.append(_check_chair_key(home, kfile, repos))
    checks.extend(_check_repos(repos, max_blob_mb=max_blob_mb))
    checks.extend(_check_shards(home))
    checks.append(_check_imports(krepo))
    checks.extend(_check_dry_run_reads(home))

    fails = [c for c in checks if c["status"] == "FAIL"]
    warns = [c for c in checks if c["status"] == "WARN"]
    verdict = "GO" if not fails else "NO-GO"
    return {
        "verdict": verdict,
        "home": str(home),
        "kernel_repo": str(krepo),
        "layout_mode": mode,
        "counts": {
            "pass": sum(1 for c in checks if c["status"] == "PASS"),
            "warn": len(warns),
            "fail": len(fails),
        },
        "blockers": [c["check"] + ": " + c["detail"] for c in fails],
        "checks": checks,
    }


def _render_text(report: dict[str, Any]) -> str:
    lines = [
        f"CUTOVER VERDICT: {report['verdict']}",
        f"Home: {report['home']} (layout_mode={report['layout_mode']})",
        f"Checks: {report['counts']['pass']} PASS, {report['counts']['warn']} WARN, {report['counts']['fail']} FAIL",
        "",
    ]
    for c in report["checks"]:
        lines.append(f"[{c['status']:4s}] {c['check']}: {c['detail']}")
        if c.get("remediation") and c["status"] != "PASS":
            lines.append(f"       -> {c['remediation']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Read-only Phase 7 cutover Go/No-Go verifier")
    ap.add_argument("--home", required=True, help="Target $HOLON_HOME directory to check")
    ap.add_argument("--kernel-repo", default=str(_ROOT), help="Path to holon kernel checkout")
    ap.add_argument("--key-file", default=str(Path.home() / ".config" / "holon" / "chair.key"),
                    help="Out-of-repo Chair signing key path (stat only; never read)")
    ap.add_argument("--max-blob-mb", type=float, default=5.0, help="Oversized git blob threshold in MB")
    ap.add_argument("--format", choices=("text", "json"), default="text")
    args = ap.parse_args(argv)

    report = run_cutover_check(
        Path(args.home),
        kernel_repo=Path(args.kernel_repo),
        key_file=Path(args.key_file),
        max_blob_mb=args.max_blob_mb,
    )
    if args.format == "json":
        print(json.dumps(report, indent=2))
    else:
        print(_render_text(report))
    return 0 if report["verdict"] == "GO" else 1


if __name__ == "__main__":
    raise SystemExit(main())

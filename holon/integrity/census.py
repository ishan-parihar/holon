"""The census: a tree read as CLASSES, and an instance read as classes (G1, G8).

G1 -- no census. 141 docs, 96 `tools/` files, 112 design records, none inventoried by owner or
consumer. No command read the tree as a set of classes, so "how much of this do we have, and who
owns it" had no answer except `find | wc -l`.

G8 -- the census covered the repo, not the instance. An 8 KB stray `work.db` at the instance root
(F9) and the config backups beside the live `holon.toml` (F10) were invisible to every gate.

Both are one shape: a population nobody counts grows without anybody deciding it should. The Record
Manifest (fcdc158) is the DECLARATION side -- one row per class, with an owner, a consumer and a
fitness claim. This module is the FACT side, and the distance between the two is the finding.

Two rules hold it together.

**A class with nothing on disk fails, and so does a file with no class.** Counting alone is a
report; a report nobody reads is a file. `--check` exits non-zero either way, so a declaration
nobody keeps and an artifact nobody declared both surface on the heartbeat that already runs
`lint`.

**The instance census never touches the live config.** G8 says so explicitly and it is the one
destructive act here: `prune` reuses `backup.prune`'s newest-N rule for `holon.toml.*`, and the
config itself is read once at the start and compared byte for byte at the end of the test that
covers it. A census that could edit the file it is describing would be the wrong instrument.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from holon.core.db import now

# The instance's own artifact classes, and where each is expected to live. A database ANYWHERE else
# under the instance root is a stray: the live one belongs in `execution/runtime/`, and anything
# else is either an experiment or a leftover, and the census names it rather than deleting it -- it
# may be someone's only copy of something.
RUNTIME = "execution/runtime"

# Both naming families the instance actually carries, measured 2026-11-18: twelve
# `holon.toml.pre-*.bak`, four `holon.toml.pre-*` with no suffix, and five `holon.toml.bak-*`.
# The Record's F10 counted nine of one family; the other was already there.
_BACKUP_GLOBS = ("holon.toml.pre-*", "holon.toml.bak-*")


def _carrier_path_from(carrier: str) -> Path:
    """A carrier resolved against the distribution. Instance-resident classes go through the
    `k`-aware `_carrier_path` instead, which prefers the instance when it has the directory."""
    text = (carrier or "").strip().strip("/")
    parts = [p for p in text.split("/") if p and p != ".."]
    repo = Path(__file__).resolve().parents[2]
    return repo.joinpath(*parts) if parts else repo


def _carrier_path(k, carrier: str) -> Path:
    """A manifest `carrier` resolved against the right root.

    A carrier naming a directory under the instance (`capabilities/`, `skills/`) belongs to the
    instance; everything else is a path in the distribution. The manifest does not say which, so
    the rule is: if the instance has it, it is the instance's, else the repo's.
    """
    text = (carrier or "").strip().strip("/")
    parts = [p for p in text.split("/") if p and p != ".."]
    home = getattr(k.home, "root", None)
    if home:
        candidate = Path(home).joinpath(*parts) if parts else Path(home)
        if candidate.exists():
            return candidate
    repo = Path(__file__).resolve().parents[2]
    return repo.joinpath(*parts) if parts else repo


def _count(path: Path) -> int:
    """How many FILES a carrier holds. A file counts as one, not as its own contents."""
    if not path.exists():
        return 0
    if path.is_file():
        return 1
    return sum(1 for p in path.rglob("*") if p.is_file())


def _bytes(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


# The populations G1 named, censused whether or not anybody has declared them. The Manifest is the
# DECLARATION side and it is new: on 2026-11-18 a live census with no declarations read "nothing is
# declared and nothing is found", which is true and useless. G1's actual ask is a census of the TREE
# -- 141 docs, 96 tools/ files, 112 design records -- so those rows exist from the start, marked
# declared or not, and a declaration refines them rather than creating them.
_STANDING = (("docs", "docs"), ("tools", "tools"), ("design-record", "docs/design"),
             ("skill", "holon/skills"), ("adapter", "adapters"), ("test", "tests"))


def repo(k) -> list[dict]:
    """The distribution read as CLASSES, with what is actually on disk (G1).

    One row per class, not per file: per-file rows would make the manifest the biggest artifact in
    the tree, which is the reason the record gives for stopping at classes. A class the Manifest
    declares joins the standing ones; a standing class nobody declared reads as `declared: False`,
    which is what `--check` reports.
    """
    declared = {m["class"]: m for m in _manifest_rows(k)}
    rows = []
    seen = set()
    for name, carrier in _STANDING:
        seen.add(name)
        rows.append(_row(name, declared.get(name), carrier))
    for name in sorted(set(declared) - seen):
        rows.append(_row(name, declared[name], declared[name]["carrier"]))
    return sorted(rows, key=lambda r: r["class"])


def _row(name: str, m: dict | None, carrier: str) -> dict:
    path = _carrier_path_from(carrier)
    return {
        "class": name, "carrier": carrier,
        "owner": (m or {}).get("owner"), "consumer": (m or {}).get("consumer"),
        "fitness": (m or {}).get("fitness"), "expiry": (m or {}).get("expiry"),
        "declared": m is not None,
        "found": _count(path), "bytes": _bytes(path), "exists": path.exists(),
    }


def _manifest_rows(k) -> list[dict]:
    """The manifest's own rows, read through its reader so the census cannot drift from it."""
    from holon.execution import manifest

    try:
        return manifest.rows(k)
    except sqlite3.OperationalError:
        return []          # no record_manifest table: nothing is declared yet, which check reports


def instance(k) -> list[dict]:
    """The instance root's artifact classes (G8).

    Classes, not a file listing: a per-file census of an instance is a `find` with extra steps and
    goes stale the moment a run directory appears. Each row is a class, its count and its size.
    """
    home = getattr(k.home, "root", None)
    if home is None:
        return []
    root = Path(home)
    rows = []
    # A stray is a database DIRECTLY at the instance root, which is what F9 actually found: an
    # 8 KB `work.db` beside `holon.toml`. NOT "any .db outside runtime" -- a first cut used that and
    # flagged `capabilities/memory/memory.db`, which is exactly where law 3 says memory's database
    # belongs. A rule that cries wolf on a legitimate store is ignored by the second tick.
    strays = [p for p in root.glob("*.db") if p.is_file()]
    rows.append({"class": "stray-db", "found": len(strays), "bytes": sum(p.stat().st_size for p in strays),
                 "detail": [str(p) for p in strays]})
    backups = []
    for pattern in _BACKUP_GLOBS:
        backups.extend(p for p in root.glob(pattern) if p.is_file())
    rows.append({"class": "config-backup", "found": len(set(backups)),
                 "bytes": sum(p.stat().st_size for p in set(backups)), "detail": []})
    runtime = root / RUNTIME
    rows.append({"class": "run-db", "found": _count(runtime), "bytes": _bytes(runtime), "detail": []})
    for name, cls in (("skills", "skill"), ("bylaws", "bylaw"), ("departments", "department"),
                      ("capabilities", "capability")):
        p = root / name
        rows.append({"class": cls, "found": _count(p), "bytes": _bytes(p), "detail": []})
    return rows


def check(k, scope: str = "repo") -> list[str]:
    """What is wrong, as sentences a reader can act on. Empty means the census agrees with itself."""
    out = []
    if scope == "instance":
        for row in instance(k):
            if row["class"] == "stray-db" and row["found"]:
                out.append(f"{row['found']} stray database(s) outside {RUNTIME}: "
                           + ", ".join(row["detail"][:5]))
        return out
    for row in repo(k):
        if not row.get("declared", True):
            out.append(f"class {row['class']!r} is censused from {row['carrier']!r} and no row in "
                       f"the Record Manifest declares it: nobody owns it or consumes it")
        elif not row["exists"]:
            out.append(f"class {row['class']!r} is declared with carrier {row['carrier']!r} "
                       f"and nothing is there")
        elif row["found"] == 0:
            out.append(f"class {row['class']!r} has an empty carrier {row['carrier']!r}")
    return out


def prune(k, keep: int | None = None) -> list[dict]:
    """Drop the older config backups, newest-N, and report what went (G8).

    `backup.prune` already removes backup DIRECTORIES under a destination; this is the other
    population -- the `holon.toml.*` copies that sit beside the live config -- and it reuses the
    same newest-N rule rather than inventing a second one. The live config is never a candidate.
    """
    home = getattr(k.home, "root", None)
    if home is None:
        return []
    root = Path(home)
    n = int(keep if keep is not None else
            (k.config.get("census", {}) or {}).get("config_backups_keep", 3) or 0)
    if n <= 0:
        return []
    found = sorted({p for pattern in _BACKUP_GLOBS for p in root.glob(pattern) if p.is_file()},
                   key=lambda p: p.stat().st_mtime, reverse=True)
    removed = []
    for old in found[n:]:
        size = old.stat().st_size
        old.unlink()
        removed.append({"path": str(old), "bytes": size})
    return removed


def brief(k, scope: str = "repo") -> str:
    """The one-line reading, for `holon status` and the CLI."""
    rows = instance(k) if scope == "instance" else repo(k)
    total = sum(r["found"] for r in rows)
    problems = check(k, scope)
    if scope == "instance":
        strays = [r for r in rows if r["class"] == "stray-db"][0]["found"]
        backups = [r for r in rows if r["class"] == "config-backup"][0]["found"]
        return (f"census: {total} instance artifacts · {strays} stray db · {backups} config backups"
                + (f" · {len(problems)} problem(s)" if problems else ""))
    return (f"census: {len(rows)} classes, {total} files"
            + (f" · {len(problems)} problem(s)" if problems else ""))


__all__ = ["repo", "instance", "check", "prune", "brief", "RUNTIME", "now"]

"""`holon backup` / `holon restore`: a consistent copy of an instance, and putting it back.

Databases are copied with SQLite's online backup API, so a backup taken while employees work is
still consistent. The copy holds work.db, memory.db, holon.toml, drivers, tailored skills,
bylaws profiles, the adapter homes (each body's isolated harness state and working memory),
and a manifest with checksums; run directories only with --with-runs.

Every `*.db`/`*.sqlite3` the instance holds is snapshotted the same way — the shard stores
under `var/db/`, the kernel's runtime aux stores (`budgets`, `circuit`, `rate_limits`,
`validation_cache`, `commands`, `claims`), `trajectory.db`, `ad/index.db`, and any
venture- or service-internal database — so a restore never resurrects a half-copied WAL.

Secrets are opt-out, not opt-in: `~/.config/holon/` (the Chair key, the employee `.chair`
keys, model/classifier keys, env files, session stores) and the instance's `web_auth.json`
ride the copy under `secrets/` at 0700/0600 — because a restore that cannot sign as the Chair
or reach the dashboard is not a restore of this organization. When
`HOLON_BACKUP_SECRETS_RECIPIENT` names an age/gpg recipient the bundle is encrypted at rest
(`secrets_bundle_mode: "age"|"gpg"`); otherwise the manifest says
`"local-0700-unencrypted"` so nothing fails silently, and `holon backup --no-secrets` is the
deliberate exclusion for an unencrypted external share.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path

from holon.core import db
from holon.core.db import now

# **WHAT A BACKUP CARRIES IS WHAT THE INSTANCE HAS, NOT A LIST SOMEBODY WROTE.**
#
# The old rule was this fixed five plus whatever a work happened to name as its workdir. Measured
# live 2026-11-14, that carried **1 of 5 departments and 0 of 13 capabilities** -- because no work
# had named them as a workdir -- and there is no source anywhere else to regenerate a capability:
# the repo has no `capabilities/` tree, and the migration that created them was a one-time import.
# So `holon restore` returned an AOS whose every check names a capability script that was not
# there: the databases came back, the organization did not.
#
# The rule now is the instance's own top level, minus what is runtime. A department added next
# month cannot fall through, because the backup does not know its name -- it walks the directory.
# `ad` is the architecture-decision index, `genome` and `governance` the derived views the
# kernel emits. They were found by the guard this rule now feeds: reported as carried by nothing,
# then added -- which is the derivation working in the direction it should.
TREES = ("config", "skills", "bylaws", "adapters", "kb", "departments", "capabilities",
         "ad", "genome", "governance", "automations")

# Runtime, not state: the databases ride the backup on their own (a consistent copy), the runs are
# the `--with-runs` switch, the isolation files are derived from the plan, and a backup inside the
# instance would copy itself into itself.
RUNTIME_TREES = ("execution", "backups", "isolation", "venv")   # venv: rebuildable, not state


def instance_trees(k) -> list[str]:
    """Every top-level tree the instance HOLDS that is its own state.

    The fixed set first, then anything else on disk that is not runtime -- so a tree the kernel
    has never heard of is still carried. This is the one derivation both the backup and the
    doctor's `backup.uncovered` read, so the copy and the guard cannot disagree about what the
    instance is made of.

    **The second half was missing until 2026-11-16.** The code filtered the fixed `TREES` tuple
    alone, so "anything else on disk" was a promise the function did not keep -- and the two
    callers then agreed with each other about the wrong set, which is why nothing caught it: the
    backup and the guard read one derivation, and that derivation dropped every unheard-of tree.
    Measured live: `state/reddit-market-scan-state.json`, a file an automation writes and updates,
    sat in a tree the manifest never carried, reported by `backup.uncovered` with the remedy "add
    it to backup.TREES" -- an instruction to edit a tuple for a tree the docstring already claimed
    to carry. A tree the kernel has never heard of is instance state by default; the alternative
    is that every new automation's data is silently outside the backup until someone reads a
    warning and edits source.

    **A tree that only CONTAINS workdirs is not state.** `in_home_workdirs` carries each workdir at
    its own relative path (`operations/live`), never its top-level ancestor -- measured 2026-10-25,
    because carrying `operations` whole would swallow nineteen operations' trees and defeat the
    `--with-runs` switch. So a top-level tree whose every entry is a workdir the DB names must be
    excluded here, or the two derivations double-cover it and the container itself becomes a
    manifest entry that no rule ever wrote. This is the trap the derivation's own docstring warns
    about one level down: walking the top level swallows the workdir containers.
    """
    root = k.home.root
    try:
        held = sorted(p.name for p in root.iterdir()
                      if p.is_dir() and not p.name.startswith("."))
    except OSError:
        held = []
    nested = {Path(t).parts[0] for t in in_home_workdirs(k)}
    return [t for t in held if t not in RUNTIME_TREES and t not in nested]


def unnamed_trees(k) -> list[str]:
    """Top-level trees the instance HOLDS that no rule carries.

    A tree the backup does not know about is reported, not silently dropped. The fixed list is
    explicit on purpose: a derivation that walked the whole top level would swallow the workdir
    containers (`operations/…`), and the design carries those at the workdir's OWN path, not the
    whole tree -- measured on the guard's own fixture, which builds `operations/live` and expects
    the manifest to name it rather than its parent.
    """
    try:
        held = sorted(p.name for p in k.home.root.iterdir()
                      if p.is_dir() and not p.name.startswith("."))
    except OSError:
        return []
    carried = set(instance_trees(k))
    for t in in_home_workdirs(k):
        carried.add(t)
    out = []
    for n in held:
        if n in carried or n in RUNTIME_TREES:
            continue
        d = k.home.root / n
        # AN EMPTY TREE HAS NOTHING TO LOSE. The digest and routine scratch directories are
        # created by the operations that write into them, so a fresh instance holds them empty
        # and a guard that names them cries wolf on every cold start -- measured 2026-11-14,
        # where the cold-start profile reported `notes-digest/` as state no rule carries while
        # it held no files at all.
        if not any(d.rglob("*")):
            continue
        out.append(n)
    return out

# A body's harness home holds the body's own binaries (`aft/aft`, a ~100 MB AFT executable).
# An adapter installer re-downloads them (`install_lib.pin_binary`), so they are not instance state:
# a backup that carries one per retained version fills the disk for nothing and `holon restore`
# would resurrect a binary older than the installed one. Config, logs and memory banks ride along.
SKIP_FILES = frozenset({"aft"})


def _sha(p: Path) -> str:
    # plan §15 X2: `db.file_checksum` is the one implementation.
    return db.file_checksum(p)


def in_home_workdirs(k) -> list[str]:
    """The instance-relative paths that a work names as its workdir, minus the ones a
    fixed tree already carries.

    Measured 2026-10-25 on the live instance: 19 tasks keep their workdir INSIDE
    `$HOLON_HOME` -- the recurring operations' own trees (`notes-digest`,
    `operation-disk-usage`, `operation-notes-digest`, `operations/disk-usage`,
    `operations/notes-digest`, `kb`). The fixed tree set (`TREES`) did not name the
    operation trees, so the bytes those operations wrote did not ride the backup, on the one
    machine where the organization exists nowhere else.

    The rule: the workdir's OWN relative path, not its top-level ancestor. A workdir at
    `operations/disk-usage` carries that path, not the whole `operations` tree -- and a
    workdir inside `execution/runtime/runs/` carries that one run directory, so the
    `with_runs` switch still means what it says.

    A workdir outside the instance is the department's own tree (a repository, a
    workspace) and is deliberately NOT copied: it is another program's files, and a
    restore would overwrite them."""
    root = k.home.root.resolve()
    out: set[str] = set()
    for (wd,) in k.wconn.execute("SELECT DISTINCT workdir FROM tasks WHERE workdir IS NOT NULL AND workdir<>''"):
        p = Path(wd).expanduser().resolve()
        if not p.is_relative_to(root) or p == root:
            continue
        rel = p.relative_to(root)
        if rel.parts[0] in TREES:
            continue  # a fixed tree already carries it
        out.add(str(rel))
    return sorted(out)


def _trees(k, with_runs: bool = False) -> list[str]:
    """The trees a backup carries: the fixed set, plus every in-home workdir, plus the
    run directories when asked. The in-home paths are added even when they are not in
    `TREES`, because a work naming them makes them instance state.

    A workdir already inside a carried tree is not carried twice: the tree already holds
    it. That keeps `with_runs` meaningful -- a workdir inside `execution/runtime/runs/`
    rides the runs tree, and does not add a second entry for the same bytes."""
    trees = instance_trees(k)
    if with_runs:
        trees.append("execution/runtime/runs")
    covered = [Path(t) for t in trees]
    for t in in_home_workdirs(k):
        p = Path(t)
        if any(p.is_relative_to(c) for c in covered):
            continue
        covered.append(p)
        trees.append(t)
    return trees


def backups(dest: str, keep: int | None = None) -> list[Path]:
    """The backup directories under `dest`, oldest first. `keep` returns only the newest `keep`."""
    found = sorted(d for d in Path(dest).expanduser().resolve().glob("holon-backup-*")
                   if d.is_dir() and (d / "manifest.json").exists())
    return found if keep is None else found[-keep:]


def unmanaged(dest: str) -> list[dict]:
    """Directories and files under `dest` that no retention rule carries, largest first.

    `prune()` globs `holon-backup-*`, which is what this kernel names its own copies. Measured on
    the live instance 2026-11-16: `backups/` held **1.3 GB**, of which **583 MB** sat in five
    directories with operator-chosen names -- `post-tombstone-2026-11-14` (355 MB),
    `aos-resilience` (125 MB), `pre-b1-…` (34 MB), `pre-ventures-import-20261024` (31 MB),
    `pre-purge-…` (28 MB) -- plus a `pre-qf-removal-….tar.gz` beside them. The glob never matched
    any of them, so the prune reported a clean run while nearly half the disk was unaccounted for,
    and no retention rule would ever reclaim them or name them.

    **REPORTED, NEVER REMOVED.** They are deliberate snapshots taken before a risky operation --
    a tombstone, a purge, a ventures import -- and deleting them by pattern would destroy the
    exact thing the operator kept them for. This is the same distinction `prune()` draws between
    debris (no manifest, nothing can use it, removed) and a backup (a manifest, kept): an
    operator-named directory is a third thing, and it belongs to the operator.

    A file directly under `dest` is listed too, because the live instance holds one there.
    """
    root = Path(dest).expanduser().resolve()
    if not root.is_dir():
        return []
    out = []
    for p in sorted(root.iterdir()):
        if p.name.startswith("holon-backup-"):
            continue
        # **A SYMLINK IS AN ENTRY, NEVER A DIRECTORY TO WALK.** `is_dir()` follows the link, so a
        # link pointing OUTSIDE `dest` had its target's bytes counted here -- measured 2026-11-16,
        # a link to a 100,000 B tree reported 100,000 B that lives outside the backup root, and
        # `rglob` would have walked the target too. A link pointing nowhere matched neither
        # `is_dir()` nor `is_file()` and was dropped, so a dangling entry in the backup directory
        # was invisible to the report and to every rule above it. Both are reported by their own
        # size (the link, not the target) and never entered: what the operator put in the backup
        # root is theirs to see, and what it points at is not ours to measure.
        if p.is_symlink():
            try:
                size = p.lstat().st_size
            except OSError:
                size = 0
            out.append({"path": str(p), "bytes": size, "kind": "link",
                        "target": os.readlink(p) if os.path.lexists(p) else None})
            continue
        if p.is_dir():
            size = sum(f.stat().st_size for f in p.rglob("*")
                       if f.is_file() and not f.is_symlink())
        elif p.is_file():
            size = p.stat().st_size
        else:
            continue
        out.append({"path": str(p), "bytes": size, "kind": "dir" if p.is_dir() else "file"})
    return sorted(out, key=lambda r: r["bytes"], reverse=True)


def prune(dest: str, keep: int = 3) -> list[dict]:
    """Drop the older backups, keeping the newest `keep`, and report what was removed.

    A backup that fills the disk it protects is worthless, and nothing had ever removed one: the
    live instance held 443 MB in six directories, 123 MB a day, on the one machine where the
    organization exists nowhere else. The removal is reported rather than silent, so a run that
    lost older history says so.

    **THE DEBRIS OF A FAILED COPY IS DEBRIS, AND IT IS REMOVED TOO.** Measured live
    2026-11-12: thirteen days of copies that stopped half-way left eight directories with no
    manifest, and `backups()` filters on a manifest -- so the prune never saw them, and they
    sat there eating the disk the backup exists to protect. A directory with no manifest is
    not a backup; it is what is left when a backup dies.
    """
    found = backups(dest)
    removed = []
    # the copies that never finished, newest first: they are not backups and nothing can use them
    debris = sorted((d for d in Path(dest).expanduser().resolve().glob("holon-backup-*")
                     if d.is_dir() and not (d / "manifest.json").exists()), reverse=True)
    for old in debris:
        size = sum(f.stat().st_size for f in old.rglob("*") if f.is_file())
        shutil.rmtree(old, ignore_errors=True)
        removed.append({"path": str(old), "bytes": size, "incomplete": True})
    for old in found[:-keep] if len(found) > keep else []:
        size = sum(f.stat().st_size for f in old.rglob("*") if f.is_file())
        shutil.rmtree(old)
        removed.append({"path": str(old), "bytes": size})
    return removed


def _copy_tree_tolerant(src: Path, dst: Path,
                        skip=None, foreign: list | None = None,
                        foreign_prefixes: tuple = ()) -> tuple[list[str], list[dict]]:
    """Copy a tree, RECORDING what it cannot open instead of failing the whole tree.

    MEASURED LIVE 2026-11-26: the last backup carried **34,610 files** and reported
    `backup.partial` — "could not carry everything: adapters" — because `shutil.copytree` raised
    `[Errno 13] Permission denied` on ONE file -- a harness's own session cache under one adapter's
    private home, owned by a different uid and written by a run that user, while the backup runs as
    the operator.

    A harness's own session cache is the least load-bearing file on the estate, and one of them the
    operator cannot open made an otherwise-complete backup read as broken — the same report-size
    problem `doctor.cap_repeats` was written for, in the one place nobody capped. Worse, `copytree`
    raises MID-WALK, so the tree was recorded as not carried while most of it was already on disk:
    the manifest understated what the copy actually holds.

    SO THE COPY RECORDS AND CONTINUES. Directories that yielded at least one file are named in
    `carried`; each unreadable file is named with its error, so nothing is silent and the manifest's
    `complete` reflects the state that was carried rather than a file that could not be opened.
    Symlinks are carried as symlinks, as `copytree(..., symlinks=True)` did.
    """
    import os
    import shutil as _shutil

    carried: list[str] = []
    denied: list[dict] = []

    def _denied_or_foreign(path: str, e: Exception) -> None:
        """A PermissionError under a `foreign_prefixes` path is FOREIGN-OWNED,
        not denied: harness-private homes (`var/harnesses/<h>/`) hold agent-owned
        caches the operator cannot open BY DESIGN — the agent user owns them and
        the kernel never shares them back. They are recorded under `foreign` so
        the manifest still says exactly what was not carried, but they do not
        fail `complete`: a backup that can only ever read its own uid's files
        would otherwise report partial forever over ephemeral skill caches
        (measured live 2026-12-22: 27 denied paths under one harness's skills/).
        Every other error — and every PermissionError outside the prefixes —
        stays `denied`, because an unreadable file the backup user SHOULD reach
        is exactly what `complete: false` exists to say."""
        entry = {"path": path, "error": f"{type(e).__name__}: {e}"[:200]}
        if (foreign is not None and isinstance(e, PermissionError)
                and any(path.startswith(p) for p in foreign_prefixes)):
            foreign.append(entry)
        else:
            denied.append(entry)

    def _copy(d: Path, rel: str) -> bool:
        target = dst / rel
        target.mkdir(parents=True, exist_ok=True)
        useful = False
        # A DIRECTORY CAN BE UNREADABLE TOO, not only a file. `os.scandir` itself raises
        # PermissionError, and the first version of this helper guarded only the file copy -- so a
        # harness session directory the operator cannot open still took the whole tree down, which
        # is the defect this function exists to end. FOUND BY RUNNING IT ON THE LIVE TREE, which
        # is the reason a live measurement is not optional.
        try:
            entries = list(os.scandir(d))
        except (PermissionError, OSError) as e:
            _denied_or_foreign(rel or str(d), e)
            return False
        for entry in entries:
                here = Path(entry.path)
                sub = f"{rel}/{entry.name}" if rel else entry.name
                # THE EXCLUSION RULE IS THE COPIER'S, NOT `copytree`'s. This helper replaced
                # `copytree(ignore=...)` to tolerate per-file denials, and the ignored names came
                # with it: a live backup carried an adapter installer's 101 MB `aft` binary
                # again (2026-12-02), the exact regression SKIP_FILES exists to prevent, so the
                # rule is applied here rather than in the caller.
                if entry.name in SKIP_FILES:
                    continue
                if skip is not None and skip(sub):
                    continue
                if entry.is_symlink():
                    _shutil.copy2(here, target / entry.name, follow_symlinks=False)
                    useful = True
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if _copy(here, sub):
                        useful = True
                    continue
                # A SOCKET, FIFO OR DEVICE NODE IS NOT STATE. `copy2` raises ENXIO on a
                # unix socket, and counting it `denied` marked a whole backup `complete:
                # false` over 38 ephemeral `.test-tmp` notify sockets (measured live
                # 2026-12-21) — a restore then reported `partial` for files that were
                # never meant to be carried. Only a regular file is worth copying.
                if not entry.is_file(follow_symlinks=False):
                    continue
                try:
                    _shutil.copy2(here, target / entry.name)
                except (PermissionError, OSError) as e:
                    _denied_or_foreign(sub, e)
                    continue
                useful = True
        # TREE-RELATIVE, ALWAYS: the root is named "" so the caller can promise the tree itself,
        # and a subdirectory is named relative to the tree. The first version inserted
        # `dst.name`, which promised `live` where the instance holds `operations/live`, and a
        # nested workdir the backup carried was therefore a tree the manifest never named --
        # doctor's `backup.uncovered` read it as uncovered and a restore skipped it.
        if useful:
            carried.append(rel)
        return useful

    if not src.is_dir():
        return carried, denied
    # THE ROOT IS A TREE TOO. `carried` names sub-directories, and a tree whose files are all at
    # its own top level added nothing at all -- so the manifest stopped naming it, and every
    # reader that trusts the manifest (the restore, doctor's `backup.uncovered`) silently stopped
    # reaching a tree that WAS copied. A directory that yielded anything is named, itself first.
    _copy(src, "")
    return carried, denied



def _off_device_dest(k, dest: Path) -> Path:
    """Resolve `dest` for an OFF-DEVICE backup, refusing a copy that cannot survive the disk.

    Two refusals, one rule: the destination must not sit inside `$HOLON_HOME` (the tree it
    protects) and must not share the instance's filesystem (`st_dev`) — a dead disk takes a
    same-device backup with it, which doctor's `backup.same_device` already warns about. The
    check walks up to the nearest EXISTING ancestor for the device compare, because `--to` may
    name a directory that does not exist yet.

    The library default stays permissive (`off_device=False`): the heartbeat's
    `[healing] backup_to` may legitimately point inside the instance, and the doctor check —
    not a raise — is the right posture there. `holon backup` asks for this check, because an
    operator typing `--to` by hand is the moment a same-disk copy stops being deliberate.
    """
    resolved = dest.expanduser().resolve()
    home = k.home.root.resolve()
    if resolved == home or home in resolved.parents:
        raise ValueError(
            f"refusing to back up inside the instance ({resolved} is under {home}): the copy "
            "would live on the tree it protects. Point --to at another disk or a synced mount, "
            "or pass --allow-same-device to override.")
    probe = resolved
    while not probe.exists() and probe != probe.parent:
        probe = probe.parent
    if probe.exists() and os.stat(probe).st_dev == os.stat(home).st_dev:
        raise ValueError(
            f"refusing to back up onto the instance's own device ({resolved} shares a "
            f"filesystem with {home}): a dead disk takes the backups too. Point --to at another "
            "disk or a synced mount, or pass --allow-same-device to override.")
    return resolved


# ── incremental (git-first) backups ──────────────────────────────────────────
#
# Sprint 1 Task 1.3: on a `multi_repo` home the instance's state splits cleanly —
# repos are Git history (`holding/`, `ventures/*`, `services/*`, `plugins/*`,
# `archive/*`), databases are SQLite (`var/db/**` plus the kernel's own two), and
# everything else is small config/state trees. Copying every repo's working tree
# on every backup duplicates what `git bundle` already stores compactly, so the
# incremental mode carries:
#   * `repos/<ns>.bundle`   — `git bundle create --all` per repo with >=1 commit
#   * `repos/<ns>.patch`    — `git diff HEAD --binary` when the repo is dirty
#   * `dbs/<home-rel>.db`   — SQLite online `.backup()` of every `var/db/**.db`
#                             plus the kernel's work/memory connections
#   * the non-repo instance trees, copied tolerantly with `.git`, `var/db`,
#     `var/backups`, `var/quarantine`, `var/locks`, `var/sockets` and the
#     snapshotted DB files themselves skipped
#   * `holon.toml` / `telegram.json`, same as the full mode
#
# `web_auth.json` and the `~/.config/holon/` secret store ARE carried now, under
# `secrets/` at 0700/0600 (see `_stage_secrets`): the 2026-12 audit measured a restore that
# could not sign as the Chair or reach the dashboard — the credential stores were the hole.

_DB_SUFFIXES = (".db", ".db-wal", ".db-shm", ".sqlite", ".sqlite3")
_VAR_SKIP_TOPS = frozenset({"backups", "quarantine", "locks", "sockets", "tmp"})

# The kernel's runtime aux stores — the admission ledger, the rate limiter, the breaker
# registry, the frozen command ids, the path-claim registry, the validation cache. All six
# ride every backup: a restore without them can repeat a side effect or re-open a circuit
# the backup had already learned. (`commands.sqlite3` and `validation_cache.sqlite3` are
# created lazily; a missing file simply carries nothing.)
RUNTIME_AUX_STORES = ("budgets.sqlite3", "circuit.sqlite3", "rate_limits.sqlite3",
                      "validation_cache.sqlite3", "commands.sqlite3", "claims.sqlite3")


def _backup_mode(k, mode: str) -> str:
    if mode in ("full", "incremental"):
        return mode
    if mode != "auto":
        raise ValueError(f"unknown backup mode: {mode!r} (expected auto|full|incremental)")
    from holon.core.topology import TopologyPaths
    return "incremental" if TopologyPaths(k.home.root).mode == "multi_repo" else "full"


def _git_out(repo: Path, *argv: str, timeout: int = 60):
    import subprocess
    return subprocess.run(["git", *argv], cwd=repo, capture_output=True,
                          text=True, timeout=timeout)


def _snapshot_db(src_conn, dst_path: Path) -> None:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    target = sqlite3.connect(dst_path, timeout=30.0)
    try:
        src_conn.backup(target)
        # A WAL-mode target keeps recent pages in `dst-wal` until the last
        # connection closes — and `close()` is not always the last word: a
        # later read-WRITE open (a restore's `db.connect(snap)`) checkpoints
        # them into the main file, changing its bytes AFTER the manifest hashed
        # it. Measured live 2026-12-21: two venture DB snapshots verified
        # corrupt on the second restore for exactly this reason. Checkpoint
        # here and drop the sidecars, so every `dbs/**.db` is self-contained.
        try:
            target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            pass
    finally:
        target.close()
    for suffix in ("-wal", "-shm", "-journal"):
        try:
            Path(str(dst_path) + suffix).unlink(missing_ok=True)
        except OSError:
            pass


# ── discovered databases ─────────────────────────────────────────────────────
#
# The fixed lists above name the stores the kernel knows about; this walk names the ones it
# does not. Measured live 2026-12-21: `trajectory.db` (capabilities/strategy), `ad/index.db`,
# `ventures/*/kb/**.db`, `services/*/data/**.db`, `var/media/**/data/**.db` and every
# `var/db/**` shard sat outside every consistent snapshot — the tree copies carried their raw
# bytes (WAL sidecars included), which is exactly the half-copied database a restore must
# never resurrect. Anything matching `*.db|*.sqlite|*.sqlite3` under the instance is a
# candidate; runtime scratch, quarantine and the backup destination itself are not.

_DB_SKIP_PARTS = frozenset({".git", "node_modules", "__pycache__"})
_DB_SKIP_PREFIXES = ("backups/", "isolation/", "venv/", "execution/runtime/",
                     "var/quarantine/", "var/backups/", "var/locks/", "var/sockets/")


def _discover_dbs(k, *, covered: set[str] | None = None,
                  exclude_prefix: str | None = None) -> list[str]:
    """Instance-relative paths of every database file the backup should snapshot.

    `covered` holds rel paths already snapshotted by name (the kernel's work/memory
    connections and the runtime aux stores); `exclude_prefix` is the backup destination's
    own home-relative path when `--to` points inside the instance, so a copy never tries to
    snapshot itself mid-write.
    """
    root = k.home.root
    covered = covered or set()
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames
                       if d not in _DB_SKIP_PARTS and not d.startswith(".")]
        for name in filenames:
            if not name.endswith((".db", ".sqlite", ".sqlite3")):
                continue
            p = Path(dirpath) / name
            try:
                rel = p.resolve().relative_to(root.resolve()).as_posix()
            except (ValueError, OSError):
                continue
            if rel in covered or rel.startswith(_DB_SKIP_PREFIXES):
                continue
            if exclude_prefix and (rel == exclude_prefix
                                   or rel.startswith(exclude_prefix + "/")):
                continue
            out.append(rel)
    return sorted(out)


def _snapshot_file_db(src: Path, dst: Path) -> str:
    """Snapshot one database file; returns the manifest `via` tag.

    SQLite's online backup API first; a file that is not a readable database (a stray
    `.db`-named artifact, a permission-denied store) falls back to a raw copy rather than
    failing the whole backup — the copy is recorded as `raw-copy` so the manifest says
    exactly what it holds.
    """
    conn = sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=30.0)
    try:
        _snapshot_db(conn, dst)
        return "discovered"
    except Exception:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        return "raw-copy"
    finally:
        conn.close()


def _restore_dbs(k, src_p: Path, dbs_dir: Path) -> list[str]:
    """Apply every `dbs/**` snapshot at its home-relative path. Shared by both modes.

    The `.db`/`.sqlite3` suffix set must match what the backup writes or an aux store
    restores as nothing. Stale `-wal`/`-shm`/`-journal` sidecars beside the destination
    are removed first: a tree copy may have carried them raw, and SQLite would replay a
    dead WAL over the consistent snapshot.
    """
    root = k.home.root
    work_rel = mem_rel = None
    try:
        work_rel = Path(k.work_db_path).resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        pass
    try:
        mem_rel = k.home.memory_db.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        pass
    restored: list[str] = []
    if not dbs_dir.is_dir():
        return restored
    for snap in sorted(p for p in dbs_dir.rglob("*")
                       if p.is_file() and p.suffix in (".db", ".sqlite3", ".sqlite")):
        rel = snap.relative_to(dbs_dir).as_posix()
        dst_path = root / rel
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        for suffix in ("-wal", "-shm", "-journal"):
            try:
                Path(str(dst_path) + suffix).unlink(missing_ok=True)
            except OSError:
                pass
        # READ-ONLY, AND `immutable` WHEN THE SNAPSHOT IS SELF-CONTAINED: a
        # read-write open on a WAL snapshot checkpoints its `-wal` into the
        # main file — mutating the backup mid-restore and failing the next
        # `verify` (measured live 2026-12-21). Even a `mode=ro` open creates
        # `-shm`/`-wal` litter beside the snapshot; `immutable=1` opens it
        # without touching the directory at all. A legacy backup that still
        # carries a `-wal` falls back to plain `ro` so the pending frames are
        # read rather than silently skipped.
        if Path(str(snap) + "-wal").exists():
            src_conn = db.connect(snap, readonly=True)
        else:
            src_conn = sqlite3.connect(
                f"file:{snap}?mode=ro&immutable=1", uri=True, timeout=30.0)
        try:
            if rel == work_rel:
                src_conn.backup(k.wconn)
            elif rel == mem_rel:
                src_conn.backup(k.mconn)
            else:
                dst_conn = db.connect(dst_path)
                try:
                    src_conn.backup(dst_conn)
                finally:
                    dst_conn.close()
        except sqlite3.Error:
            # A `*.db|*.sqlite|*.sqlite3`-named file that is NOT a database
            # (a harness's `memory_wire.sqlite` text store — measured in
            # tests/test_integrity.py's adapter-homes fixture) rode the backup
            # as a raw copy; restore carries the same bytes back rather than
            # raising on a store that was never SQLite. The kernel's own two
            # connections are exempt: they are always real databases, so a
            # failure there is a corrupt snapshot and must surface.
            if rel in (work_rel, mem_rel):
                raise
            shutil.copy2(snap, dst_path)
        finally:
            src_conn.close()
        restored.append(rel)
    return restored


# ── secrets bundle ───────────────────────────────────────────────────────────
#
# `~/.config/holon/` holds the credentials the organization cannot regenerate: the Chair
# key, ~100 employee `.chair` keys, the model/classifier keys, the env files and session
# stores. `web_auth.json` is the dashboard's credential store. Both ride `secrets/` at
# 0700/0600 — or encrypted at rest when HOLON_BACKUP_SECRETS_RECIPIENT names a recipient.

def _secrets_home(k=None) -> Path:
    """The secrets home THIS instance uses — `home.secrets_home`, so a scratch
    home's backup/restore reads and writes `<home>/.secrets`, never the live
    `~/.config/holon` (the same leak `chair_key_path` had, measured 2026-12-22).
    `k=None` keeps the historical default for callers with no kernel handle."""
    if k is not None:
        return k.home.secrets_home
    return Path("~/.config/holon").expanduser()


def _stage_secrets(k, out: Path, *, include: bool,
                   secrets_home: Path | None = None) -> str:
    """Copy the credential stores into `out/secrets/`; returns the manifest mode tag.

    Modes: `"excluded"` (--no-secrets), `"absent"` (nothing to carry), `"age"`/`"gpg"`
    (encrypted bundle, plaintext removed), `"local-0700-unencrypted"` (the honest
    fallback — the manifest never lets an unencrypted secrets copy pass as encrypted).
    """
    if not include:
        return "excluded"
    src_home = (secrets_home or _secrets_home(k)).expanduser()
    pieces: list[tuple[Path, str]] = []
    if src_home.is_dir():
        for p in sorted(src_home.rglob("*")):
            if p.is_file() and not p.is_symlink():
                pieces.append((p, f"config/holon/{p.relative_to(src_home).as_posix()}"))
    web_auth = k.home.root / "web_auth.json"
    if web_auth.is_file():
        pieces.append((web_auth, "web_auth.json"))
    if not pieces:
        return "absent"
    sec = out / "secrets"
    sec.mkdir(mode=0o700)
    try:
        os.chmod(sec, 0o700)
    except OSError:
        pass
    for src, arc in pieces:
        dst = sec / arc
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        try:
            os.chmod(dst, 0o600)
        except OSError:
            pass
    mode = _encrypt_secrets(sec, out)
    return mode or "local-0700-unencrypted"


def _encrypt_secrets(sec: Path, out: Path) -> str | None:
    """Encrypt `secrets/` into `out/secrets.tar.<ext>` and remove the plaintext tree.

    The recipient comes from `HOLON_BACKUP_SECRETS_RECIPIENT` (an age recipient or a gpg
    key id/email — no instance specifics live in the kernel). `age` is preferred, `gpg`
    the fallback; with no recipient configured the plaintext 0700 tree stays and the
    caller reports `local-0700-unencrypted`.
    """
    import subprocess
    import tarfile
    recipient = os.environ.get("HOLON_BACKUP_SECRETS_RECIPIENT", "").strip()
    if not recipient:
        return None
    tar_path = out / "secrets.tar"
    with tarfile.open(tar_path, "w") as tf:
        tf.add(sec, arcname="secrets")
    tool = "age" if shutil.which("age") else ("gpg" if shutil.which("gpg") else None)
    if tool is None:
        tar_path.unlink(missing_ok=True)
        return None
    enc_path = out / f"secrets.tar.{tool}"
    if tool == "age":
        cmd = ["age", "-r", recipient, "-o", str(enc_path), str(tar_path)]
    else:
        cmd = ["gpg", "--batch", "--yes", "--trust-model", "always",
               "--recipient", recipient, "--output", str(enc_path),
               "--encrypt", str(tar_path)]
    proc = subprocess.run(cmd, capture_output=True, timeout=120)
    tar_path.unlink(missing_ok=True)
    if proc.returncode != 0 or not enc_path.exists():
        enc_path.unlink(missing_ok=True)
        return None
    shutil.rmtree(sec, ignore_errors=True)
    try:
        os.chmod(enc_path, 0o600)
    except OSError:
        pass
    return tool


def _extract_secrets(src_p: Path, k, *,
                     secrets_home: Path | None = None) -> list[str]:
    """Restore the secrets bundle from `secrets/` or an encrypted `secrets.tar.*`.

    `secrets/config/holon/<rel>` lands back under the secrets home, `secrets/web_auth.json`
    back at the instance root. Returns `(restored_paths, notes)`: the paths written, plus
    one note when an encrypted bundle cannot be decrypted here — reported, never raised:
    the databases are the last line of defence and they are already back by the time this
    runs.
    """
    import subprocess
    import tarfile
    import tempfile

    home = (secrets_home or _secrets_home(k)).expanduser()
    restored: list[str] = []
    notes: list[str] = []
    bundle = src_p / "secrets"
    tmp = None
    enc = None
    for cand in (src_p / "secrets.tar.age", src_p / "secrets.tar.gpg"):
        if cand.exists():
            enc = cand
            break
    if enc is not None:
        tmp = Path(tempfile.mkdtemp(prefix="holon-secrets-restore-"))
        tar_path = tmp / "secrets.tar"
        if enc.suffix == ".age":
            cmd = ["age", "-d", "-o", str(tar_path), str(enc)]
        else:
            cmd = ["gpg", "--batch", "--yes", "-o", str(tar_path), "-d", str(enc)]
        proc = subprocess.run(cmd, capture_output=True, timeout=120)
        if proc.returncode != 0 or not tar_path.exists():
            shutil.rmtree(tmp, ignore_errors=True)
            return [], [f"secrets: encrypted bundle present but decrypt failed "
                        f"({enc.name}); restore it on a host that holds the recipient key"]
        with tarfile.open(tar_path) as tf:
            tf.extractall(tmp, filter="data")
        bundle = tmp / "secrets"
    if not bundle.is_dir():
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        return restored, notes
    for p in sorted(bundle.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(bundle).as_posix()
        if rel == "web_auth.json":
            target = k.home.root / "web_auth.json"
        elif rel.startswith("config/holon/"):
            target = home / rel[len("config/holon/"):]
        else:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, target)
        try:
            os.chmod(target, 0o600)
        except OSError:
            pass
        restored.append(str(target))
    # The bundle's contract is 0700 dirs / 0600 files — `copy2` preserves the
    # backup's modes but `mkdir(parents=True)` leaves ancestors at the umask, so
    # a restored `keys/` read 0755 (measured in the 2026-12-21 DR drill). Tighten
    # every directory that now holds a restored secret, and the secrets home
    # itself, back to 0700.
    secret_dirs = {home}
    for t in restored:
        tp = Path(t)
        try:
            rel_parts = tp.relative_to(home).parts[:-1]
        except ValueError:
            continue  # web_auth.json lives at the instance root, not under home
        cur = home
        for part in rel_parts:
            cur = cur / part
            secret_dirs.add(cur)
    for d in secret_dirs:
        try:
            os.chmod(d, 0o700)
        except OSError:
            pass
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    return restored, notes


def _incremental_skip(tree_rel: str, snap_rels: set[str]):
    """A `skip(rel)` predicate for `_copy_tree_tolerant`.

    `tree_rel` is the tree's home-relative path (`"var"`, `"capabilities"`,
    `"operations/live"`); `rel` is the entry's path inside it, so the home
    path is `f"{tree_rel}/{rel}"`. Skips `.git` everywhere (repo history rides
    the bundles), the snapshotted DB files themselves (they ride `dbs/`), and
    — only for the top-level `var/` tree — its regenerable runtime subtrees.
    """
    is_var = tree_rel == "var"

    def skip(rel: str) -> bool:
        parts = rel.split("/")
        if ".git" in parts:
            return True
        if f"{tree_rel}/{rel}" in snap_rels:
            return True
        if is_var:
            if parts[0] in _VAR_SKIP_TOPS:
                return True
            if parts[0] == "db" and rel.rsplit("/", 1)[-1].endswith(_DB_SUFFIXES):
                return True
        return False
    return skip


def _backup_incremental(k, out: Path, with_runs: bool = False, *,
                        include_secrets: bool = True,
                        secrets_home: Path | None = None) -> dict:
    import sqlite3 as _sq
    from holon.core.topology import TopologyPaths

    root = k.home.root
    tp = TopologyPaths(root)
    repos_out = out / "repos"
    dbs_out = out / "dbs"
    repos_out.mkdir()
    dbs_out.mkdir()

    # ── 1. git bundles + dirty-state patches ──────────────────────────────
    repos: dict[str, dict] = {}
    failures: list[dict] = []
    repo_top_levels: set[str] = set()
    bundle_repos = dict(tp.all_repos())
    # Archived ventures are repos too: bundle them, then let the `archive/`
    # tree copy carry their working files minus `.git`.
    if tp.archive.is_dir():
        for child in sorted(tp.archive.iterdir()):
            if child.is_dir() and (child / ".git").exists():
                bundle_repos[f"archive:{child.name}"] = child
    for ns, repo in bundle_repos.items():
        rel = repo.relative_to(root).as_posix()
        repo_top_levels.add(rel.split("/", 1)[0])
        entry: dict = {"path": rel}
        if not (repo / ".git").exists():
            entry["is_git"] = False
            repos[ns] = entry
            continue
        head = _git_out(repo, "rev-parse", "HEAD")
        if head.returncode != 0:
            entry["warning"] = "no commits yet; nothing to bundle"
            repos[ns] = entry
            continue
        entry["is_git"] = True
        entry["head"] = head.stdout.strip()
        branch = _git_out(repo, "rev-parse", "--abbrev-ref", "HEAD")
        entry["branch"] = branch.stdout.strip() if branch.returncode == 0 else "unknown"
        status = _git_out(repo, "status", "--porcelain", "-uall")
        dirty = [ln[3:] for ln in status.stdout.splitlines() if len(ln) > 3] \
            if status.returncode == 0 else []
        entry["dirty"] = dirty[:200]
        entry["dirty_count"] = len(dirty)
        safe_ns = ns.replace(":", "_")
        bundle_path = repos_out / f"{safe_ns}.bundle"
        b = _git_out(repo, "bundle", "create", str(bundle_path), "--all", timeout=120)
        if b.returncode != 0:
            entry["bundle_error"] = (b.stderr or b.stdout).strip()[:300]
            failures.append({"tree": f"repos/{safe_ns}", "error": entry["bundle_error"]})
        else:
            entry["bundle"] = f"repos/{safe_ns}.bundle"
        if dirty:
            diff = _git_out(repo, "diff", "HEAD", "--binary", timeout=120)
            if diff.returncode == 0 and diff.stdout:
                (repos_out / f"{safe_ns}.patch").write_text(diff.stdout)
                entry["patch"] = f"repos/{safe_ns}.patch"
        repos[ns] = entry

    # ── 2. SQLite online snapshots ────────────────────────────────────────
    dbs: dict[str, dict] = {}
    snap_rels: set[str] = set()

    def _snap_conn(conn, path: Path, label: str) -> None:
        try:
            rel = path.resolve().relative_to(root.resolve()).as_posix()
        except (ValueError, OSError):
            rel = label
        snap_rels.add(rel)
        dst = dbs_out / rel
        try:
            _snapshot_db(conn, dst)
            dbs[rel] = {"bytes": dst.stat().st_size, "via": label}
        except Exception as e:
            failures.append({"tree": f"dbs/{rel}", "error": f"{type(e).__name__}: {e}"[:300]})

    # The kernel's own two connections first — they are the authoritative,
    # consistent copies (WAL-safe) of the work and memory stores wherever
    # `Home` resolved them.
    _snap_conn(k.wconn, Path(k.work_db_path), "work")
    _snap_conn(k.mconn, k.home.memory_db, "memory")
    # Every remaining shard under var/db/.
    if tp.db_dir.is_dir():
        for p in sorted(tp.db_dir.rglob("*.db")):
            try:
                rel = p.resolve().relative_to(root.resolve()).as_posix()
            except (ValueError, OSError):
                continue
            if rel in snap_rels:
                continue
            src = _sq.connect(f"file:{p}?mode=ro", uri=True, timeout=30.0)
            try:
                _snap_conn(src, p, "shard")
            finally:
                src.close()
    # The kernel's runtime aux stores — ALL SIX, the same set the full mode carries.
    # Incremental mode skips the whole `execution/` tree as runtime, so without this a
    # git-first backup silently lost the admission ledger, the rate limiter, the
    # breaker registry, the frozen command ids and the path-claim registry — the
    # stores a restore needs to not repeat a side effect or re-open a learned circuit.
    for name in RUNTIME_AUX_STORES:
        src = root / "execution" / "runtime" / name
        if not src.exists():
            continue
        conn = _sq.connect(f"file:{src}?mode=ro", uri=True, timeout=30.0)
        try:
            _snap_conn(conn, src, "runtime")
        finally:
            conn.close()

    # ── 2b. every OTHER database the instance holds ───────────────────────
    # trajectory.db, ad/index.db, venture/service-internal DBs, var/media DBs,
    # var/db/*.sqlite3 — the stores no fixed list names. Snapshotted through the
    # same online API so a restore never meets a half-copied WAL.
    try:
        exclude_prefix = out.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        exclude_prefix = None
    for rel in _discover_dbs(k, covered=snap_rels, exclude_prefix=exclude_prefix):
        src = root / rel
        if not src.is_file():
            continue
        dst = dbs_out / rel
        via = _snapshot_file_db(src, dst)
        dbs[rel] = {"bytes": dst.stat().st_size, "via": via}

    # ── 3. config files (same rule as full mode) ──────────────────────────
    if k.home.config_file.exists():
        shutil.copy2(k.home.config_file, out / "holon.toml")
    for token_src in (k.home.root / "telegram.json",
                      Path.home() / ".config" / "holon" / "telegram.json"):
        if token_src.exists():
            shutil.copy2(token_src, out / "telegram.json")
            break

    # ── 3b. the credential stores ─────────────────────────────────────────
    secrets_mode = _stage_secrets(k, out, include=include_secrets,
                                  secrets_home=secrets_home)

    # ── 4. non-repo trees, tolerantly, with snapshots/repos excluded ───────
    carried: list[str] = []
    denied: list[dict] = []
    # Agent-owned files under the harness-private homes are unreadable to the
    # backup user BY DESIGN — recorded, never denied (see `_denied_or_foreign`).
    foreign: list[dict] = []
    trees = [t for t in instance_trees(k) if t not in repo_top_levels]
    if with_runs:
        # `--with-runs` means the same thing in both modes: the run directories
        # under execution/runtime/runs ride the copy. They are the one part of
        # the runtime tree a backup may carry.
        trees.append("execution/runtime/runs")
    covered = [Path(t) for t in trees]
    for t in in_home_workdirs(k):
        p = Path(t)
        if any(p.is_relative_to(c) for c in covered):
            continue
        covered.append(p)
        trees.append(t)
    for t in trees:
        src = root / t
        if not src.is_dir():
            continue
        try:
            got, refused = _copy_tree_tolerant(
                src, out / t, skip=_incremental_skip(t, snap_rels),
                foreign=foreign, foreign_prefixes=("harnesses/",) if t == "var" else ())
            carried.append(t)
            carried.extend(f"{t}/{g}" for g in got if g)
            denied.extend({"tree": t, **d} for d in refused)
            # Incremental mode skips whole subtrees by design (.git, var/db,
            # var/backups, ...), so "carried nothing" is the NORMAL answer for
            # an empty or fully-skipped tree — a failure only when the copier
            # was actually DENIED paths it meant to carry.
            if refused:
                failures.append({"tree": t,
                                 "error": f"{len(refused)} denied path(s): "
                                          f"{refused[0]['error']}"[:400]})
        except Exception as e:
            failures.append({"tree": t, "error": str(e)[:400]})
    # The repo top-levels are carried by the bundles/patches, not by tree copy.
    for top in sorted(repo_top_levels):
        carried.append(top)

    links = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_symlink())
    files = sorted(p for p in out.rglob("*") if p.is_file())
    manifest = {
        "instance_id": k.auth.instance_id, "created_at": now(), "with_runs": with_runs,
        "mode": "incremental",
        "complete": not failures, "failures": failures, "denied": denied,
        "foreign_unreadable": foreign, "links": links,
        "migrations": {db: [r[0] for r in conn.execute("SELECT name FROM schema_migrations ORDER BY name")]
                       for db, conn in (("work", k.wconn), ("memory", k.mconn))},
        "trees": carried,
        "repos": repos,
        "dbs": dbs,
        "secrets_bundle_mode": secrets_mode,
        "files": {str(p.relative_to(out)): _sha(p) for p in files},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return {"path": str(out), "mode": "incremental", "files": len(files),
            "links": len(links), "complete": not failures,
            "failed_trees": len(failures), "failures": failures,
            "repos": len(repos), "dbs": len(dbs),
            "secrets_bundle_mode": secrets_mode}


def backup(k, dest: str, with_runs: bool = False, *, off_device: bool = False,
           mode: str = "auto", include_secrets: bool = True,
           secrets_home: Path | None = None) -> dict:
    """A consistent copy of the instance.

    `mode`: `"auto"` (default — `incremental` on a `multi_repo` home, `full`
    otherwise), `"full"` (the tree-copy backup), or `"incremental"` (git-first:
    repo bundles + SQLite snapshots + non-repo trees).

    `off_device=True` refuses a destination inside `$HOLON_HOME` or on the instance's own
    filesystem — the `holon backup` command's posture; the heartbeat's scheduled copy leaves
    it off and relies on doctor's `backup.same_device` warning instead.

    FIRST: the agent re-states its OWN ACLs, as the agent. Only the owner of a file may set
    its ACL, and the harness creates its session files 0700 — a chmod 0700 on a file carrying
    a POSIX ACL rewrites that ACL's MASK, so every named entry on it reads `#effective:---`
    and the operator cannot read it. Measured 2026-11-12: the isolation apply repaired the
    state store, the next backup read every file, and the one after that denied a read again
    — on a file the agent had created since, whose mask was `---` again. The default ACL
    cannot prevent it: the default governs what the file INHERITS, and the chmod comes
    after.

    So the repair happens here, immediately before the copy, on every path that backs up.
    The backup is the thing that needs the read, so the backup is the thing that asks.
    """
    repair = getattr(k, "_repair_agent_state", None)
    if callable(repair):
        repair()
    root = _off_device_dest(k, Path(dest)) if off_device else Path(dest).expanduser().resolve()
    stamp = now()[:19].replace(":", "").replace("-", "")
    out, n = root / f"holon-backup-{stamp}", 0
    while out.exists():
        # two backups in the same second (a manual one beside the heartbeat's, or a re-run)
        # shared a path, and `mkdir` failed — losing the second while reporting a backup taken
        n += 1
        out = root / f"holon-backup-{stamp}-{n}"
    out.mkdir(parents=True)
    resolved = _backup_mode(k, mode)
    if resolved == "incremental":
        return _backup_incremental(k, out, with_runs=with_runs,
                                   include_secrets=include_secrets,
                                   secrets_home=secrets_home)
    for name, conn in (("work.db", k.wconn), ("memory.db", k.mconn)):
        target = db.connect(out / name)
        conn.backup(target)
        target.close()
    # THE AOS RUNTIME STORES ARE PART OF THE INSTANCE, NOT DERIVED SCRATCH. A restore
    # without them loses what the kernel admitted (budgets, frozen command ids) and
    # what it validated, so the next claim after a restore can repeat a side effect
    # or re-open a circuit the backup had already learned. ALL SIX ride every backup —
    # the 2026-12 audit found circuit/rate_limits silently absent from both modes.
    # Copied with SQLite's own backup API so a WAL reader sees a consistent database.
    dbs_out = out / "dbs"
    dbs_out.mkdir()
    dbs: dict[str, dict] = {}
    home_root = k.home.root
    for name in RUNTIME_AUX_STORES:
        src = k.home.runtime_dir / name
        if not src.exists():
            continue
        target = db.connect(out / name)
        source = db.connect(src)
        try:
            source.backup(target)
        finally:
            source.close()
            target.close()
    # Every OTHER database the instance holds gets the same consistent snapshot under
    # `dbs/` at its home-relative path — trajectory.db, ad/index.db, the var/db shards,
    # venture- and service-internal stores. The tree copies below still carry the raw
    # files; `_restore_dbs` overwrites them with these snapshots and drops stale WAL
    # sidecars, so the restore is never a half-copied database.
    covered: set[str] = set()
    for conn_path in (Path(k.work_db_path), k.home.memory_db):
        try:
            covered.add(conn_path.resolve().relative_to(home_root.resolve()).as_posix())
        except (ValueError, OSError):
            pass
    try:
        exclude_prefix = out.resolve().relative_to(home_root.resolve()).as_posix()
    except (ValueError, OSError):
        exclude_prefix = None
    for rel in _discover_dbs(k, covered=covered, exclude_prefix=exclude_prefix):
        src = home_root / rel
        if not src.is_file():
            continue
        dst = dbs_out / rel
        via = _snapshot_file_db(src, dst)
        dbs[rel] = {"bytes": dst.stat().st_size, "via": via}
    if dbs_out.exists() and not any(dbs_out.iterdir()):
        dbs_out.rmdir()
    if k.home.config_file.exists():
        shutil.copy2(k.home.config_file, out / "holon.toml")
    # The dashboard bot's token. It is instance state -- `$HOLON_HOME/telegram.json`, outside
    # git by design (AGENTS.md: keys live in the instance) -- and `instance_trees` only carries
    # DIRECTORIES, so a top-level file was silently outside every backup. A restore on a new
    # machine therefore produced an instance whose digest had nowhere to go: the adapter found no
    # token, every send failed, and the Chair received nothing. `doctor`'s telegram.token check
    # names it now, but a backup that cannot restore the surface is the defect, not the message.
    #
    # 2026-11-22: the token MOVED to `~/.config/holon/telegram.json`, because the instance tree is
    # a git repository and the file had been committed there. A backup that only looked at the
    # instance root would have silently stopped carrying the credential -- the exact failure this
    # block exists to prevent, wearing a different hat. The instance path is still read first, so
    # an instance that keeps its own token keeps its own backup.
    for token_src in (k.home.root / "telegram.json",
                      Path.home() / ".config" / "holon" / "telegram.json"):
        if token_src.exists():
            shutil.copy2(token_src, out / "telegram.json")
            break
    # The credential stores — `~/.config/holon/` and `web_auth.json` — under `secrets/`
    # at 0700/0600, encrypted at rest when HOLON_BACKUP_SECRETS_RECIPIENT is set. This is
    # the fix for the audit's P0: a restore that cannot sign as the Chair is not a
    # restore of this organization. `--no-secrets` is the deliberate exclusion.
    secrets_mode = _stage_secrets(k, out, include=include_secrets,
                                  secrets_home=secrets_home)
    trees = _trees(k, with_runs)
    carried, failures = [], []
    # PER-FILE DENIALS, not per-tree: one harness session cache the operator cannot open must not
    # make an otherwise-complete backup read as broken. See `_copy_tree_tolerant`.
    denied: list[dict] = []
    foreign: list[dict] = []   # agent-owned, unreadable BY DESIGN — recorded, not denied
    for t in trees:
        src = k.home.root / t
        if not src.is_dir():
            # a tree that is not on disk is NOT carried and NOT promised: a workdir the DB
            # names but the disk does not hold has nothing to carry (measured on the live
            # instance, 2026-10-26: two operation workdirs that never ran), and a manifest
            # that promises them makes a restore report success while the tree never comes
            # back -- and silences doctor's `backup.uncovered`, which reads the manifest.
            # The missing-workdir case is doctor's own finding, not the backup's.
            continue
        try:
            # **SYMLINKS ARE CARRIED AS SYMLINKS.** `shutil.copytree` follows them by
            # default, and a link that does not resolve on this machine is then an ERROR --
            # measured live 2026-11-12: career-pipeline carries 12 pooled links and 11 of
            # them are DANGLING here, because they point into the organism tree
            # (`../../../foundations/...`) and the live instance's layout is not that tree.
            # The copy died on them, mid-way, and the daily backup had been incomplete for
            # THIRTEEN DAYS with every guard reading green.
            #
            # A link is a link. It resolves wherever the pool is actually pooled, and a
            # backup that cannot resolve it has nothing to say about it -- it is a fact
            # about the SOURCE tree, not a failure of the copy. The links are listed in the
            # manifest so they are visible rather than silently carried.
            got, refused = _copy_tree_tolerant(
                src, out / t, foreign=foreign,
                foreign_prefixes=("harnesses/",) if t == "var" else ())
            # The manifest names INSTANCE-relative tree paths (`operations/live`), not bare
            # directory names: the restore and doctor both read these keys.
            carried.append(t)
            carried.extend(f"{t}/{g}" for g in got if g)
            denied.extend({"tree": t, **d} for d in refused)
            # AND A TREE THAT YIELDED NOTHING IS STILL A TREE THAT WAS NOT CARRIED. The tolerant
            # copy records per-file denials and continues, which is the whole point -- but a tree
            # whose every entry was denied (or whose directory itself could not be scanned) must
            # still appear in `failures`, or `complete` claims coverage the copy never achieved and
            # the restore reports a tree that is not there. Tolerating a FILE is not tolerating a
            # TREE.
            if not got:
                failures.append({"tree": t,
                                 "error": (f"{len(refused)} denied path(s): "
                                           f"{refused[0]['error']}"[:400]) if refused
                                 else "the tree carried nothing"})
        except Exception as e:   # ONE tree must not lose the whole backup.
            # So a tree that cannot be carried is RECORDED, not fatal: the databases and the
            # config are already safe in this copy, and the rest is now a visible fact.
            failures.append({"tree": t, "error": str(e)[:400]})
    links = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_symlink())
    files = sorted(p for p in out.rglob("*") if p.is_file())
    manifest = {
        "instance_id": k.auth.instance_id, "created_at": now(), "with_runs": with_runs,
        "mode": "full",
        "complete": not failures, "failures": failures, "denied": denied,
        "foreign_unreadable": foreign, "links": links,
        "migrations": {db: [r[0] for r in conn.execute("SELECT name FROM schema_migrations ORDER BY name")]
                       for db, conn in (("work", k.wconn), ("memory", k.mconn))},
        "trees": carried,
        "dbs": dbs,
        "secrets_bundle_mode": secrets_mode,
        "files": {str(p.relative_to(out)): _sha(p) for p in files},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return {"path": str(out), "files": len(files), "links": len(links), "complete": not failures,
            "failed_trees": len(failures), "failures": failures,
            "dbs": len(dbs), "secrets_bundle_mode": secrets_mode}


def _restore_incremental(k, src_p: Path, check: dict, *,
                         secrets_home: Path | None = None) -> dict:
    """Restore an incremental (git-first) backup.

    Trees land exactly as the full mode's do (the manifest's `trees` names only
    what was tree-copied — repo top-levels are carried as bundles, not files).
    Databases come back from `dbs/` through SQLite's own backup API, so a shard
    that was not open in this kernel is recreated at its home-relative path.
    Git bundles are RECOVERY ARTIFACTS, not auto-applied state: a restore does
    not rewrite repo history or working trees — `git clone <bundle>` (or
    `git fetch` inside the existing repo) is the deliberate operator step, and
    the manifest's per-repo `head`/`dirty` record says what the bundle holds.
    """
    manifest = check["manifest"]
    root = k.home.root
    trees = sorted(set(manifest.get("trees") or []) | {"execution/runtime/runs"},
                   key=lambda t: (t.count("/"), t))
    for t in trees:
        if (src_p / t).is_dir():
            dst = root / t
            if dst.exists():
                keep = {p for p in dst.rglob("*") if p.name in SKIP_FILES and p.is_file()}
                others = [p for p in dst.rglob("*")
                          if (p.is_file() or p.is_symlink()) and p not in keep]
                for p in others:
                    p.unlink()
            shutil.copytree(src_p / t, dst, ignore=shutil.ignore_patterns(*SKIP_FILES),
                            dirs_exist_ok=True, symlinks=True)
    restored_dbs = _restore_dbs(k, src_p, src_p / "dbs")
    if (src_p / "holon.toml").exists():
        shutil.copy2(src_p / "holon.toml", k.home.config_file)
    if (src_p / "telegram.json").exists():
        shutil.copy2(src_p / "telegram.json", k.home.root / "telegram.json")
        try:
            (k.home.root / "telegram.json").chmod(0o600)
        except OSError:
            pass
    _, secrets_notes = _extract_secrets(src_p, k, secrets_home=secrets_home)
    failures = list(manifest.get("failures") or [])
    failures.extend(secrets_notes)
    return {"restored_from": str(src_p), "instance_id": manifest["instance_id"],
            "mode": "incremental", "dbs": restored_dbs,
            "repos": sorted((manifest.get("repos") or {}).keys()),
            "partial": bool(failures), "failures": failures}


def verify(src: str) -> dict:
    src_p = Path(src).expanduser().resolve()
    manifest = json.loads((src_p / "manifest.json").read_text())
    bad = [f for f, h in manifest["files"].items() if not (src_p / f).exists() or _sha(src_p / f) != h]
    return {"manifest": manifest, "corrupt": bad}


def restore(k, src: str, *, secrets_home: Path | None = None) -> dict:
    """Restore into the open instance. The TREES come first, the DATABASES last.

    The order is the fix, not a detail. A tree copy can raise -- and the tree this instance
    actually owns is the one that raises, because a backup now carries pooled symlinks AS
    symlinks (see `backup` above) and a restore that FOLLOWED them would have to resolve
    every one. Measured 2026-11-13, on a backup the new backup code produces: a dangling
    pooled link raised `shutil.Error` in the tree copy, AFTER `source.backup(conn)` had
    already replaced work.db and memory.db -- so the instance ended a mix of the backup's
    databases and the live trees, the work made since that backup was gone, and the raise
    itself said nothing about the databases. The copies are ordered so the destructive one
    is last: a tree that cannot be carried leaves the instance as it was, and the operator
    decides what to do.
    """
    src_p = Path(src).expanduser().resolve()
    check = verify(src)
    if check["corrupt"]:
        raise ValueError(f"backup is corrupt: {check['corrupt'][:5]}")
    if (check["manifest"].get("mode") or "full") == "incremental":
        return _restore_incremental(k, src_p, check, secrets_home=secrets_home)
    # parents before children: a restore that handled `operations` before `operations/disk-usage`
    # would wipe the child it had just restored.
    trees = sorted(set((check["manifest"].get("trees") or list(TREES)) + ["execution/runtime/runs"]),
                   key=lambda t: (t.count("/"), t))
    for t in trees:
        if (src_p / t).is_dir():
            dst = k.home.root / t
            if dst.exists():
                # Keep what the backup does not carry: a body binary the installer owns is deliberately
                # absent, so a plain replace would leave a department whose harness cannot start.
                # A LINK is replaced too: `copytree` refuses to overwrite an existing link with
                # the copy's own ("File exists"), so a dangling pooled link in the instance --
                # which `is_file()` does not see, because it does not resolve -- has to be
                # unlinked for the tree to land at all.
                keep = {p for p in dst.rglob("*") if p.name in SKIP_FILES and p.is_file()}
                others = [p for p in dst.rglob("*")
                          if (p.is_file() or p.is_symlink()) and p not in keep]
                for p in others:
                    p.unlink()
            # A link is a link (the backup's own rule, the same words): a pooled link is a fact
            # about the SOURCE tree, so a restore carries it as a link and resolves nothing.
            shutil.copytree(src_p / t, dst, ignore=shutil.ignore_patterns(*SKIP_FILES),
                            dirs_exist_ok=True, symlinks=True)
    for name, conn in (("work.db", k.wconn), ("memory.db", k.mconn)):
        source = db.connect(src_p / name)
        source.backup(conn)
        source.close()
    # The runtime aux stores sit at the backup ROOT in full mode (incremental mode
    # carries them under `dbs/`). Until 2026-12-21 this loop did not exist: the files
    # were copied into every backup and never restored — the same silent-loss shape
    # as the missing `circuit`/`rate_limits` stores.
    for name in RUNTIME_AUX_STORES:
        aux_src = src_p / name
        if not aux_src.exists():
            continue
        aux_dst = k.home.runtime_dir / name
        aux_dst.parent.mkdir(parents=True, exist_ok=True)
        source = db.connect(aux_src)
        target = db.connect(aux_dst)
        try:
            source.backup(target)
        finally:
            source.close()
            target.close()
    # Every other database the backup snapshotted under `dbs/` lands at its
    # home-relative path through the same online API — AFTER the tree copies, so a
    # raw `.db`/`-wal` the trees carried is overwritten by the consistent snapshot
    # and its dead sidecars are dropped. Older backups have no `dbs/` and restore
    # exactly as before.
    restored_dbs = _restore_dbs(k, src_p, src_p / "dbs")
    if (src_p / "holon.toml").exists():
        shutil.copy2(src_p / "holon.toml", k.home.config_file)
    # ...and the dashboard token beside it, so a restored instance can still reach the Chair.
    # Written 0600: it is a credential, and the copy's own mode is preserved by copy2.
    if (src_p / "telegram.json").exists():
        shutil.copy2(src_p / "telegram.json", k.home.root / "telegram.json")
        try:
            (k.home.root / "telegram.json").chmod(0o600)
        except OSError:
            pass
    # The credential bundle — `~/.config/holon/` and `web_auth.json` — back to its
    # homes at 0600. An undecryptable bundle is a reported note, not a refusal.
    _, secrets_notes = _extract_secrets(src_p, k, secrets_home=secrets_home)
    # The manifest says whether every tree was carried, and WHICH ones failed. A restore that
    # ignores it reports success for a copy that is missing a tree: the tree that failed keeps
    # its LIVE copy (it was never carried, so it was never replaced), so the instance is a mix
    # of two timelines and the operator believes it is whole. It is a REPORT, not a refusal --
    # refusing would leave the operator with no restore at all, and the backup is the last line
    # of defence.
    failures = list(check["manifest"].get("failures") or [])
    failures.extend(secrets_notes)
    return {"restored_from": str(src_p), "instance_id": check["manifest"]["instance_id"],
            "dbs": restored_dbs,
            "partial": bool(failures), "failures": failures}

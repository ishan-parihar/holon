"""Instance layout. Every path derives from HOLON_HOME; nothing names a harness.

HOLON_HOME/
  holon.toml                     instance config
  config/drivers/*.toml             harness drivers (adapters contribute these)
  execution/runtime/work.db         delegated work (single writer: holon.execution)
  execution/runtime/runs/<run_id>/  briefs + results
  capabilities/memory/memory.db     project memory (single writer: holon.capabilities.memory)
  capabilities/strategy/trajectory.db   intent hierarchy (read-only to the kernel)
  capabilities/logbook/logbook.db       human evidence (read-only to the kernel)
"""

from __future__ import annotations

import os
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

# Canonical distribution root (L0) so capabilities/execution/integrity share one constant.
DIST = Path(__file__).resolve().parents[2]

_INSTANCE_ROOT = re.compile(r"(?<![\w.])(?:/home|/Users|/root)(?:/[^/\s`)\],]+)*/holon(?P<tail>/[^\s`)\]]*)?")
_HOST_HOME = re.compile(r"(?<![\w.])/(?:home|Users|root)(?:/[^/\s`)\],]+)")


def _instance_relative(text: str) -> str:
    """Map a bare absolute host path in operator-facing prose to a name for it."""
    def repl(m: re.Match[str]) -> str:
        tail = (m.group("tail") or "").lstrip("/")
        return "the instance's" + (f" {tail}" if tail else "")
    if not text:
        return ""
    return _HOST_HOME.sub("the operator's home", _INSTANCE_ROOT.sub(repl, text))


class HomeNotSet(RuntimeError):
    pass


class KernelCheckoutHomeError(HomeNotSet):
    """`HOLON_HOME` resolves to a kernel SOURCE checkout, not an instance home.

    Subclasses `HomeNotSet` so the CLI answers it with exit code 2 — the same
    contract as "no home configured", because the remediation is the same:
    point `HOLON_HOME`/`--home` at the instance.
    """


_V2_TOPOLOGY_MARKERS = ("holding", "ventures", "services", "plugins")


def _discover_enclosing_v2_home(start: Path | None = None) -> Path | None:
    """Walk upward from `start` (default: cwd) to find an enclosing multi-repo `$HOLON_HOME`.

    Requires BOTH `holon.toml` AND at least one v2 topology directory marker so a stray
    `holon.toml` in an unrelated checkout is never mistaken for an instance root.
    """
    try:
        cur = (start if start is not None else Path.cwd()).resolve()
    except OSError:
        return None
    for candidate in (cur, *cur.parents):
        if (candidate / "holon.toml").is_file() and any(
            (candidate / marker).is_dir() for marker in _V2_TOPOLOGY_MARKERS
        ):
            return candidate
    return None


@dataclass(frozen=True)
class Home:
    root: Path

    @classmethod
    def resolve(cls, explicit: str | os.PathLike | None = None) -> "Home":
        raw = explicit or os.environ.get("HOLON_HOME")
        if not raw:
            found = _discover_enclosing_v2_home()
            if found is not None:
                return cls(found)
            raise HomeNotSet("HOLON_HOME is not set (export it or pass --home)")
        # A Home object stringified carries its repr ("Home(root=PosixPath('...')")
        # -- a cwd-relative path that bootstraps a phantom instance wherever the
        # caller happens to stand (measured 2026-10-25: a test passed
        # `--home str(home)` and the suite planted whole instance trees in the
        # repository root). A repr is never a home; refuse it by name.
        if isinstance(raw, str) and raw.startswith("Home("):
            raise HomeNotSet(
                f"--home received a Home object's repr, not a path: {raw[:80]}... "
                "stringify the root instead (str(home.root))")
        return cls(Path(raw).expanduser().resolve())

    @property
    def config_file(self) -> Path:
        return self.root / "holon.toml"

    @property
    def drivers_dir(self) -> Path:
        return self.root / "config" / "drivers"

    @property
    def runtime_dir(self) -> Path:
        return self.root / "execution" / "runtime"

    @property
    def secrets_home(self) -> Path:
        """Where this instance's out-of-instance secrets live.

        `HOLON_SECRETS_DIR` wins outright — the directory-level twin of
        `HOLON_CHAIR_KEY_FILE`. The PRIMARY instance (`~/holon`, the layout every
        unit, doc and default already assumes — `keys.py`, `mcp.py`) keeps the
        historical `~/.config/holon`, outside the instance tree so harness
        profiles that deny `~/.config` never hand an agent the Chair key. EVERY
        OTHER home keeps `<root>/.secrets`: measured live 2026-12-22, `holon init`
        on a scratch `HOLON_HOME` minted a fresh `<instance>.chair` into the LIVE
        `~/.config/holon/keys/` — credential-shaped strays accumulating in the
        operator's real key namespace (185 files at the time of the fix), one per
        scratch instance ever initialized on the machine. `.secrets` is already a
        sensitive-path segment (`holon.core.secrets`), so the secret scanners and
        the isolation walk treat it exactly like `secrets/` or `keys/`.
        """
        env = os.environ.get("HOLON_SECRETS_DIR")
        if env:
            return Path(env).expanduser()
        primary = Path("~/holon").expanduser().resolve()
        if self.root.expanduser().resolve() == primary:
            return Path("~/.config/holon").expanduser()
        return self.root / ".secrets"

    @staticmethod
    def _multi_repo(root: Path) -> bool:
        """`layout_mode()` without a module-level import cycle (topology is L0 too,
        but paths is imported by nearly everything — keep the dependency lazy)."""
        from holon.core.topology import layout_mode
        return layout_mode(root) == "multi_repo"

    @staticmethod
    def _db_initialized(path: Path) -> bool:
        """True when `path` is a work database the kernel has migrated (has
        `schema_migrations`). Read-only probe; any fault reads as not-initialized,
        which is the conservative answer (keep the legacy file)."""
        try:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2.0)
            try:
                return conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name='schema_migrations'").fetchone() is not None
            finally:
                conn.close()
        except sqlite3.Error:
            return False

    @property
    def work_db(self) -> Path:
        """The delegated-work database.

        `legacy_single`: `execution/runtime/work.db`, unchanged.

        `multi_repo`: the holding shard `var/db/holding.db` — the same file
        `TopologyPaths.holding_db`, `ShardRouter` and `KernelPool` open — so the
        CLI, the pool and a bare `Kernel(home)` can never disagree about where
        work lives (the two-home split that grew a ghost `execution/runtime/
        work.db` beside the real shard). The legacy path is kept ONLY while it
        is the sole populated work store: a `var/db/holding.db` that exists but
        was never migrated (no `schema_migrations`) beside a legacy work.db is a
        half-finished migration, and answering the shard would open an EMPTY
        database over live rows — so the legacy file wins until the shard is
        initialized.
        """
        legacy = self.runtime_dir / "work.db"
        if not self._multi_repo(self.root):
            return legacy
        shard = self.root / "var" / "db" / "holding.db"
        if not legacy.exists():
            return shard
        if not shard.exists():
            return legacy
        return shard if self._db_initialized(shard) else legacy

    @property
    def runs_dir(self) -> Path:
        return self.runtime_dir / "runs"

    @property
    def memory_db(self) -> Path:
        """The institutional-memory database (single writer: `holon.capabilities.memory`).

        `legacy_single`: `capabilities/memory/memory.db`, unchanged.

        `multi_repo`: the canonical v2 shard `var/db/memory/memory.db` — EXCEPT
        while the legacy file is the only memory store on disk. The live
        instance's 166 MB memory.db still sits at the legacy path and
        `var/db/memory/` is empty; repointing unconditionally would orphan it.
        Once the memory store moves under `var/db/memory/` (or a fresh v2 home
        is scaffolded with no legacy file), the shard path wins.
        """
        legacy = self.root / "capabilities" / "memory" / "memory.db"
        if not self._multi_repo(self.root):
            return legacy
        shard = self.root / "var" / "db" / "memory" / "memory.db"
        if shard.exists() or not legacy.exists():
            return shard
        return legacy

    @property
    def bylaws_units_dir(self) -> Path:
        return self.root / "bylaws" / "units"

    @property
    def bylaws_registry(self) -> Path:
        return self.root / "bylaws" / "registry.md"

    # **THE BRICK/STORE SPLIT MOVED THESE AND THE PROPERTIES DID NOT FOLLOW.** Measured 2026-11-15:
    # `capabilities/strategy/trajectory.db` and `capabilities/logbook/logbook.db` do not exist. The
    # real files are `<unit>/sub-systems/trajectory/data/trajectory.db` and
    # `<unit>/store/logbook.db` (4.35 MB, 7,984 rows). `context._logbook` returns early on the missing
    # path, so the brief's "Related logbook entries (human evidence)" block never appeared for anyone,
    # with no log line and no degraded flag -- the absence is identical to "no evidence". And
    # `doctor`'s `extstore.version` check `continue`d past both, so it could never fire.
    #
    # These stay filesystem properties because `context._logbook(home, ...)` has no kernel. The
    # authoritative resolution is `bylaws.units.store(k, slug)`; `doctor`'s extstore check uses this layer, not the resolver, so a unit that
    # moves its store again is followed there rather than silently absent.
    def _store(self, filename: str, fallback: Path) -> Path:
        """Discover a capability store by its declared filename, not by an instance's layout.

        These were hardcoded instance sub-paths (`capabilities/strategy/sub-systems/trajectory/
        data/trajectory.db`), which is one organization's directory shape baked into the kernel:
        a different instance with the same capability and a different store layout resolved to a
        path that did not exist, and every reader failed silently as "no evidence". The
        authoritative owner is the unit manifest (`bylaws.units.store`); this filesystem
        discovery is the kernel-independent fallback for readers that have no kernel, and it
        finds the file wherever the capability actually put it. The declared fallback is used
        only when no store exists yet.
        """
        caps = self.root / "capabilities"
        if caps.is_dir():
            for p in sorted(caps.rglob(filename)):
                if p.is_file():
                    return p
        return fallback

    @property
    def trajectory_db(self) -> Path:
        return self._store("trajectory.db", self.root / "capabilities" / "trajectory" / "trajectory.db")

    @property
    def logbook_db(self) -> Path:
        return self._store("logbook.db", self.root / "capabilities" / "logbook" / "logbook.db")

    def run_dir(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    def _tombstoned_paths(self) -> tuple[Path, ...]:
        """Filesystem subjects the lifecycle registry has tombstoned (B5).

        Read-only sqlite (mode=ro) against work.db; stdlib only, no execution-layer import
        (paths is core). Absent db, absent table/column (pre-0047), or any store fault
        yields (): a cold home keeps creating its trees, and a broken registry must not
        stop the kernel booting -- it merely loses tombstone protection until repaired.
        """
        try:
            if not self.work_db.is_file():
                return ()
            conn = sqlite3.connect(f"file:{self.work_db}?mode=ro", uri=True)
            try:
                rows = conn.execute(
                    "SELECT subject_path FROM automation_lifecycle "
                    "WHERE state='tombstoned' AND subject_path IS NOT NULL "
                    "AND subject_path != ''").fetchall()
            finally:
                conn.close()
        except Exception:
            return ()
        return tuple(Path(r[0]).expanduser() for r in rows if r[0])

    def ensure(self) -> None:
        # The kernel creates only ITS OWN trees. Creating the parent of a capability store
        # (`capabilities/strategy/...`) planted one organization's directory layout in every
        # fresh home, including homes that never enable that capability.
        # B5: a tombstoned subject (e.g. capabilities/logbook) is NOT recreated -- neither
        # the directory itself nor anything under it -- or every tick resurrects a parent
        # the registry deliberately put down.
        tombstoned = [p.resolve() for p in self._tombstoned_paths()]
        for d in (
            self.drivers_dir,
            self.runs_dir,
            self.memory_db.parent,
            # The two stores the kernel itself owns. Their *declared* fallback parents are
            # created so a cold home can open them before any capability is installed; a
            # capability that moves its store is still discovered by `_store()`.
            self.trajectory_db.parent,
            self.logbook_db.parent,
        ):
            if tombstoned:
                resolved = d.resolve()
                if any(resolved == p or resolved.is_relative_to(p) for p in tombstoned):
                    continue
                if any(p.is_relative_to(resolved) for p in tombstoned):
                    # mkdir(parents=True) would recreate the tombstoned ancestor en route.
                    continue
            d.mkdir(parents=True, exist_ok=True)

def distribution_root() -> Path:
    """The distribution this code runs from: the checkout holding docs/, adapters/ and holon/.

    The root is decided by structure, not by a magic index: walk up from this file until the
    directory that holds both `holon/` and `docs/`. Counting parents was how this went wrong --
    `holon/cli.py` needs one hop, `holon/integrity/doctor.py` needs two, and the writer
    (`holon init`) and the reader (`doctor`) each picked their own, so every healthy cold start
    compared two different paths and warned about a stale checkout that did not exist.

    It lives HERE rather than in the interface layer because the reader is integrity, not cli:
    a pure path rule in `cli.py` is what made `doctor` reach into the interface layer at
    module scope (W5.3, `layers.interface`). The root is decided by structure; so is its home.
    """
    for parent in Path(__file__).resolve().parents:
        if (parent / "holon").is_dir() and (parent / "docs").is_dir():
            return parent
    return Path(__file__).resolve().parents[1]   # a harness that ships the package alone


def looks_like_kernel_checkout(root: Path) -> bool:
    """True if `root` is a kernel SOURCE checkout, not an instance home (K-3).

    The 2026-11-23 live defect: a dev checkout was run with `HOLON_HOME=~/holon`, so `venv/`,
    `tests/`, `docs/`, `scripts/`, `research/` and a second empty `work.db` were written at the
    instance root, and `doctor scope.stray` had to name nine stray directories. An instance home
    and a kernel checkout are different things, and confusing them is how the leak happened.

    The signal is structural and must not false-positive on an instance that merely *is* a git
    repo (the live ~/holon is one, with its own .git). A kernel checkout carries the package AND
    its migrations AND a packaging file; an instance carries `holon.toml` and never the migrations
    tree. Both present is the ambiguous middle; the migrations tree is the deciding marker, because
    only the kernel ships `holon/migrations/`.
    """
    root = Path(root)
    return ((root / "holon" / "migrations").is_dir()
            and (root / "holon" / "__init__.py").exists()
            and ((root / "pyproject.toml").exists() or (root / "setup.py").exists()))

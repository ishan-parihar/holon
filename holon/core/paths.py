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
from dataclasses import dataclass
from pathlib import Path


class HomeNotSet(RuntimeError):
    pass


@dataclass(frozen=True)
class Home:
    root: Path

    @classmethod
    def resolve(cls, explicit: str | os.PathLike | None = None) -> "Home":
        raw = explicit or os.environ.get("HOLON_HOME")
        if not raw:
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
    def work_db(self) -> Path:
        return self.runtime_dir / "work.db"

    @property
    def runs_dir(self) -> Path:
        return self.runtime_dir / "runs"

    @property
    def memory_db(self) -> Path:
        return self.root / "capabilities" / "memory" / "memory.db"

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

    def ensure(self) -> None:
        # The kernel creates only ITS OWN trees. Creating the parent of a capability store
        # (`capabilities/strategy/...`) planted one organization's directory layout in every
        # fresh home, including homes that never enable that capability.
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

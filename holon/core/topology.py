"""Canonical path resolver for Holon's Hybrid Holding-Company multi-repo topology.

Layer: L0 (stdlib-only, zero upward imports).

Supports safe coexistence during migration via `layout_mode(home)`:
  - `"multi_repo"` when `holding/holding.toml` or `ventures/` exists
  - `"legacy_single"` otherwise (e.g., legacy `departments/` layout)
"""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

SLUG_RE = re.compile(r"^[a-z][a-z0-9-]{0,48}[a-z0-9]$|^[a-z]$")

CANONICAL_VENTURES: tuple[str, ...] = (
    "career-pipeline",
    "freelance-agency",
    "community-loo",
    "design-aesthetics",
    "oss-growth",
    "trading-ops",
)
CANONICAL_SERVICES: tuple[str, ...] = ("opportunity-recon",)
CANONICAL_PLUGINS: tuple[str, ...] = ("lifeos",)
CANONICAL_ARCHIVED: tuple[str, ...] = ("pioneer", "noida-lane")

# Legacy fake departments absorbed directly into native AOS core planes (Phase 1).
ABSORBED_DEPARTMENTS: dict[str, str] = {
    "ops": "holon.planes.immune",
    "platform-ops": "holon.planes.platform",
    "tools": "holon.planes.registry",
}

# Canonical directory tree inside every venture/service repo.
REPO_SUBDIRS: tuple[str, ...] = (
    "objectives",
    "adrs",
    "guards",
    "processes",
    "scripts",
    "skills",
    "roster",
    "kb",
    "data",
    "var",
)

# Canonical runtime directories under `$HOLON_HOME/var/`.
VAR_SUBDIRS: tuple[str, ...] = (
    "db",
    "db/ventures",
    "db/services",
    "db/plugins",
    "db/memory",
    "backups",
    "media",
    "runs",
    "logs",
    "locks",
    "sockets",
)

# Default shared-service feeds for `opportunity-recon`.
DEFAULT_OPPORTUNITY_FEEDS: tuple[dict, ...] = (
    {"name": "jobs", "version": 1, "format": "jsonl", "schema": "opportunity.job.v1"},
    {"name": "contracts", "version": 1, "format": "jsonl", "schema": "opportunity.contract.v1"},
    {"name": "signals", "version": 1, "format": "jsonl", "schema": "opportunity.signal.v1"},
)

# Media extensions that should live in `var/media/<slug>/` rather than Git history.
HEAVY_MEDIA_EXTS: frozenset[str] = frozenset({
    ".mp4", ".mov", ".mkv", ".avi", ".webm",
    ".wav", ".mp3", ".flac", ".ogg", ".m4a",
    ".psd", ".ai", ".fig", ".sketch", ".blender", ".blend",
    ".zip", ".tar", ".gz", ".xz", ".zst", ".7z",
    ".parquet", ".feather", ".arrow", ".sqlite", ".db",
})

# Secret-scrub patterns re-exported from the single L0 source of truth (`holon.core.secrets`).
from holon.core.secrets import SECRET_CONTENT_RE, SECRET_FILENAME_RE  # noqa: E402,F401


def validate_slug(slug: str) -> str:
    """Validate a venture, service, plugin, or memory-scope slug."""
    s = str(slug or "").strip()
    if not s or not SLUG_RE.fullmatch(s) or ".." in s or "/" in s:
        raise ValueError(f"invalid workspace slug: {slug!r} (expected lowercase [a-z0-9-]+)")
    return s


@dataclass(frozen=True)
class TopologyRegistry:
    """The dynamic topology authority: which repos this home holds.

    Read from `<home>/holding/shared_registry.toml` by `load_registry`. The
    `CANONICAL_*` tuples are the BOOTSTRAP SEED written into a brand-new home —
    they are defaults for scaffolding, never an allowlist: any slug that passes
    `validate_slug` is a first-class member once the registry names it.
    """

    ventures: tuple[str, ...] = ()
    services: tuple[str, ...] = ()
    plugins: tuple[str, ...] = ()
    archived: tuple[str, ...] = ()
    planes: dict[str, str] = field(default_factory=dict)

    def members(self, kind: str) -> tuple[str, ...]:
        """`"ventures"|"services"|"plugins"|"archived"` → its slug tuple."""
        try:
            return getattr(self, kind)
        except AttributeError:
            raise ValueError(f"unknown registry kind: {kind!r}") from None


def load_registry(home: Path | str) -> TopologyRegistry:
    """Load `<home>/holding/shared_registry.toml` as the topology authority.

    A home with NO registry file yet gets the `CANONICAL_*` bootstrap seeds —
    that fallback exists solely so `init_workspace` can scaffold a brand-new
    home; once the file exists it is the whole truth (a present-but-empty
    `[registry]` means "no members", not "use the seeds"). Every slug is run
    through `validate_slug`, so a corrupt entry fails loudly here rather than
    resolving to a path nobody declared.
    """
    paths = TopologyPaths(Path(home))
    f = paths.shared_registry_toml
    if not f.is_file():
        return TopologyRegistry(
            ventures=CANONICAL_VENTURES,
            services=CANONICAL_SERVICES,
            plugins=CANONICAL_PLUGINS,
            archived=CANONICAL_ARCHIVED,
        )
    data = tomllib.loads(f.read_text(encoding="utf-8"))
    reg = data.get("registry") or {}
    planes = data.get("planes") or {}

    def _slugs(key: str) -> tuple[str, ...]:
        return tuple(validate_slug(str(s)) for s in (reg.get(key) or []))

    return TopologyRegistry(
        ventures=_slugs("ventures"),
        services=_slugs("services"),
        plugins=_slugs("plugins"),
        archived=_slugs("archived"),
        planes={str(k): str(v) for k, v in planes.items()},
    )


def known_scopes(home: Path | str) -> set[str]:
    """Every scope label this workspace can answer for.

    `holding` plus `venture:<slug>`/`service:<slug>`/`plugin:<slug>` for every slug
    the topology knows three ways: named by a PRESENT `shared_registry.toml`
    (the canonical bootstrap seeds do not count — they describe a home that has
    not been written yet), present as a repo dir, or present as a shard DB file.
    A repo-only plugin with zero DB is still a known scope: its shard is created
    on first writable open.
    """
    tp = TopologyPaths(Path(home))
    known = {"holding"}
    if tp.shared_registry_toml.is_file():
        try:
            reg = load_registry(tp.home)
            for kind in ("ventures", "services", "plugins"):
                known |= {f"{kind[:-1]}:{s}" for s in reg.members(kind)}
        except Exception:
            pass
    for kind, parent in (("venture", tp.ventures), ("service", tp.services),
                         ("plugin", tp.plugins)):
        if parent.is_dir():
            for d in parent.iterdir():
                if d.is_dir() and not d.name.startswith("."):
                    try:
                        known.add(f"{kind}:{validate_slug(d.name)}")
                    except ValueError:
                        pass
    for kind, d in (("venture", tp.db_dir / "ventures"),
                    ("service", tp.db_dir / "services"),
                    ("plugin", tp.db_dir / "plugins")):
        if d.is_dir():
            for f in d.glob("*.db"):
                try:
                    known.add(f"{kind}:{validate_slug(f.stem)}")
                except ValueError:
                    pass
    return known


def layout_mode(home: Path | str) -> str:
    """Detect `"multi_repo"` vs `"legacy_single"` layout without mutating anything."""
    root = Path(home)
    if (root / "holding" / "holding.toml").is_file() or (root / "ventures").is_dir():
        return "multi_repo"
    return "legacy_single"


@dataclass(frozen=True)
class TopologyPaths:
    """Canonical path resolver for a Hybrid Holding-Company `$HOLON_HOME`."""

    home: Path

    def __post_init__(self) -> None:
        object.__setattr__(self, "home", Path(self.home))

    @property
    def mode(self) -> str:
        return layout_mode(self.home)

    # --- holding ---
    @property
    def holding(self) -> Path:
        return self.home / "holding"

    @property
    def holding_toml(self) -> Path:
        return self.holding / "holding.toml"

    @property
    def goal_pipeline(self) -> Path:
        return self.holding / "goal-pipeline"

    @property
    def board_packs(self) -> Path:
        return self.holding / "board" / "packs"

    @property
    def adrs(self) -> Path:
        return self.holding / "adrs"

    @property
    def guards(self) -> Path:
        return self.holding / "guards"

    @property
    def roster_toml(self) -> Path:
        return self.holding / "roster.toml"

    @property
    def shared_registry_toml(self) -> Path:
        return self.holding / "shared_registry.toml"

    # --- repos ---
    @property
    def ventures(self) -> Path:
        return self.home / "ventures"

    def venture(self, slug: str) -> Path:
        return self.ventures / validate_slug(slug)

    @property
    def services(self) -> Path:
        return self.home / "services"

    def service(self, slug: str) -> Path:
        return self.services / validate_slug(slug)

    @property
    def plugins(self) -> Path:
        return self.home / "plugins"

    def plugin(self, slug: str) -> Path:
        return self.plugins / validate_slug(slug)

    @property
    def archive(self) -> Path:
        return self.home / "archive"

    def archived(self, slug: str) -> Path:
        return self.archive / validate_slug(slug)

    # --- var / runtime / sharded DBs ---
    @property
    def var(self) -> Path:
        return self.home / "var"

    @property
    def db_dir(self) -> Path:
        return self.var / "db"

    @property
    def holding_db(self) -> Path:
        return self.db_dir / "holding.db"

    def venture_db(self, slug: str) -> Path:
        return self.db_dir / "ventures" / f"{validate_slug(slug)}.db"

    def service_db(self, slug: str) -> Path:
        return self.db_dir / "services" / f"{validate_slug(slug)}.db"

    def plugin_db(self, slug: str) -> Path:
        return self.db_dir / "plugins" / f"{validate_slug(slug)}.db"

    def memory_db(self, scope: str) -> Path:
        return self.db_dir / "memory" / f"{validate_slug(scope)}.db"

    @property
    def telemetry_db(self) -> Path:
        return self.db_dir / "telemetry.db"

    @property
    def backups_dir(self) -> Path:
        return self.var / "backups"

    @property
    def media_dir(self) -> Path:
        return self.var / "media"

    def media(self, slug: str) -> Path:
        return self.media_dir / validate_slug(slug)

    @property
    def runs_dir(self) -> Path:
        return self.var / "runs"

    @property
    def logs_dir(self) -> Path:
        return self.var / "logs"

    @property
    def locks_dir(self) -> Path:
        return self.var / "locks"

    @property
    def sockets_dir(self) -> Path:
        return self.var / "sockets"

    def all_repos(self) -> dict[str, Path]:
        """Return `{namespace: repo_path}` for every existing workspace repo."""
        out: dict[str, Path] = {}
        if self.holding.is_dir():
            out["holding"] = self.holding
        for prefix, parent in (
            ("venture", self.ventures),
            ("service", self.services),
            ("plugin", self.plugins),
        ):
            if parent.is_dir():
                for child in sorted(parent.iterdir()):
                    if child.is_dir() and not child.name.startswith("."):
                        out[f"{prefix}:{child.name}"] = child
        return out

    def resolve_goal_pipeline(self, fallback: Path | None = None) -> Path:
        """Prefer `$HOLON_HOME/holding/goal-pipeline`, falling back to `fallback` when absent."""
        if self.goal_pipeline.is_dir():
            return self.goal_pipeline
        if fallback is not None:
            return Path(fallback)
        return self.goal_pipeline


def resolve_goal_pipeline_dir(home: Path | str | None = None, repo_root: Path | str | None = None,
                              explicit: Path | str | None = None) -> Path:
    """Resolve `goal-pipeline/` in priority order: explicit > `$HOLON_HOME/holding/goal-pipeline` > repo fallback."""
    if explicit:
        return Path(explicit)
    if home:
        cand = TopologyPaths(Path(home)).goal_pipeline
        if cand.is_dir():
            return cand
    if repo_root:
        return Path(repo_root) / "goal-pipeline"
    if home:
        return TopologyPaths(Path(home)).goal_pipeline
    return Path("goal-pipeline")

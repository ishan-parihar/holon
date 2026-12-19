"""Canonical path resolver for Holon's Hybrid Holding-Company multi-repo topology.

Layer: L0 (stdlib-only, zero upward imports).

Supports safe coexistence during migration via `layout_mode(home)`:
  - `"multi_repo"` when `holding/holding.toml` or `ventures/` exists
  - `"legacy_single"` otherwise (e.g., legacy `departments/` layout)
"""

from __future__ import annotations

import re
from dataclasses import dataclass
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

# Secret-scrub patterns shared by git_sync and migration tooling (zero secrets in Git!).
SECRET_FILENAME_RE = re.compile(
    r"(?:^|/)(?:\.env(?:\.[^/]+)?|.*\.key|.*\.pem|.*\.token|telegram.*\.json|credentials\.json|secrets/.*)$",
    re.IGNORECASE,
)
SECRET_CONTENT_RE = re.compile(
    r"Bearer\s+[A-Za-z0-9._~+/=-]{20,}"
    r"|\b(?:sk|pk|ghp|gho|glpat|xox[bap]|ntn)[-_][A-Za-z0-9_-]{16,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\b\d{8,10}:[A-Za-z0-9_-]{35}\b"
)


def validate_slug(slug: str) -> str:
    """Validate a venture, service, plugin, or memory-scope slug."""
    s = str(slug or "").strip()
    if not s or not SLUG_RE.fullmatch(s) or ".." in s or "/" in s:
        raise ValueError(f"invalid workspace slug: {slug!r} (expected lowercase [a-z0-9-]+)")
    return s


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

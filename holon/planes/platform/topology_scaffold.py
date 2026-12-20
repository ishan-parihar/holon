"""Canonical inside-repo scaffolding and shared-service feed contracts.

Layer: L3 (`holon.planes.platform.topology_scaffold`).
"""

from __future__ import annotations

import json
import subprocess
import tomllib
from pathlib import Path
from typing import Iterable

from holon.core.secrets import CANONICAL_GITIGNORE_SECURITY_BLOCK
from holon.core.topology import (
    CANONICAL_ARCHIVED,
    CANONICAL_PLUGINS,
    CANONICAL_SERVICES,
    CANONICAL_VENTURES,
    DEFAULT_OPPORTUNITY_FEEDS,
    REPO_SUBDIRS,
    VAR_SUBDIRS,
    TopologyPaths,
    TopologyRegistry,
    load_registry,
    validate_slug,
)
from holon.planes.platform.layout_manifest import render_default_layout_toml

CANONICAL_GITIGNORE = """# Runtime & ephemeral state (never commit)
var/
*.db
*.db-wal
*.db-shm
*.sqlite*
*.genome-lock
*.bak
*.bak*
*.corrupt-*
*.tmp
*.tmp*
.genome/index.db*
__pycache__/
*.pyc
.DS_Store

# Heavy media (store in $HOLON_HOME/var/media/<slug>/)
*.mp4
*.mov
*.mkv
*.avi
*.webm
*.wav
*.mp3
*.flac
*.psd
*.ai
*.blend
*.zip
*.tar
*.tar.gz
*.parquet

""" + CANONICAL_GITIGNORE_SECURITY_BLOCK

EXTERNAL_ACTIONS_CONTRACT_STUB = """# Fail-closed v1 external-action contract (signed via `holon permit sign`).
schema_version = 1
repo = ""
max_spend_usd = 0.0
contract_status = "draft"      # draft | active | suspended

# Declared allowed external actions (empty by default).
# [[clauses]]
# id = "EA-001"
# name = "Describe the external action"
# channel = "channel_name"
# allowed_processes = ["P-001"]
# entry_sha256 = ""
# max_per_day = 1
# max_spend_usd = 0.0
# validator_guards = ["G-001"]
# rollback_or_kill_switch = "revoke"
# status = "draft"             # draft | active | revoked | expired
# signed_by = ""
# signed_at = ""
# expires_at = ""
# spend_override_approved = false
# signature = ""
"""


def render_holding_toml(org_name: str = "holon-holding") -> str:
    return (
        "[holding]\n"
        f'name = "{org_name}"\n'
        'schema_version = 1\n'
        'layout = "multi_repo"\n'
        'goal_pipeline = "goal-pipeline"\n'
        'shared_registry = "shared_registry.toml"\n'
    )


_DEFAULT_PLANES = {
    "ops": "holon.planes.immune",
    "platform-ops": "holon.planes.platform",
    "tools": "holon.planes.registry",
}


def render_shared_registry_toml(
    ventures: Iterable[str] = CANONICAL_VENTURES,
    services: Iterable[str] = CANONICAL_SERVICES,
    plugins: Iterable[str] = CANONICAL_PLUGINS,
    archived: Iterable[str] = CANONICAL_ARCHIVED,
    planes: dict | None = None,
) -> str:
    def _arr(items: Iterable[str]) -> str:
        return "[" + ", ".join(f'"{validate_slug(x)}"' for x in items) + "]"

    plane_map = _DEFAULT_PLANES if planes is None else dict(planes)
    plane_lines = "".join(f'{k} = "{v}"\n' for k, v in sorted(plane_map.items()))
    return (
        "[registry]\n"
        "version = 1\n"
        f"ventures = {_arr(ventures)}\n"
        f"services = {_arr(services)}\n"
        f"plugins = {_arr(plugins)}\n"
        f"archived = {_arr(archived)}\n"
        "\n"
        "[planes]\n"
        + plane_lines
    )


def upsert_registry_slug(home: Path | str, kind: str, slug: str) -> TopologyRegistry:
    """Register `slug` under `kind` in `<home>/holding/shared_registry.toml`.

    `kind` is one of `"ventures"`, `"services"`, `"plugins"`, `"archived"`.
    The registry is the dynamic topology authority: scaffolding a repo without
    registering it here would leave a directory the registry does not know.
    Existing members and `[planes]` are preserved; a slug already present is a
    no-op. Returns the registry as written.
    """
    s = validate_slug(slug)
    if kind not in ("ventures", "services", "plugins", "archived"):
        raise ValueError(f"unknown registry kind: {kind!r}")
    paths = TopologyPaths(Path(home))
    reg = load_registry(paths.home)
    members = {
        "ventures": list(reg.ventures),
        "services": list(reg.services),
        "plugins": list(reg.plugins),
        "archived": list(reg.archived),
    }
    if s not in members[kind]:
        members[kind].append(s)
    new = TopologyRegistry(
        ventures=tuple(members["ventures"]),
        services=tuple(members["services"]),
        plugins=tuple(members["plugins"]),
        archived=tuple(members["archived"]),
        planes=dict(reg.planes),
    )
    paths.holding.mkdir(parents=True, exist_ok=True)
    paths.shared_registry_toml.write_text(render_shared_registry_toml(
        ventures=new.ventures, services=new.services,
        plugins=new.plugins, archived=new.archived,
        planes=new.planes or None))
    return new


def render_venture_toml(slug: str, *, subscribed_services: Iterable[str] = ()) -> str:
    s = validate_slug(slug)
    subs = "[" + ", ".join(f'"{x}"' for x in subscribed_services) + "]"
    return (
        "[venture]\n"
        f'slug = "{s}"\n'
        "version = 1\n"
        'status = "active"\n'
        'external_actions = "external_actions.contract.toml"\n'
        f"subscribed_services = {subs}\n"
        "\n"
        "[storage]\n"
        f'db = "var/db/ventures/{s}.db"\n'
        f'media = "var/media/{s}"\n'
        "\n"
        "[git]\n"
        "max_git_blob_mb = 5\n"
    )


def render_service_toml(slug: str, *, feeds: Iterable[dict] = ()) -> str:
    s = validate_slug(slug)
    feed_list = list(feeds) or (list(DEFAULT_OPPORTUNITY_FEEDS) if s == "opportunity-recon" else [])
    lines = [
        "[service]",
        f'slug = "{s}"',
        "version = 1",
        'access = "read_only_feeds"',
        'external_actions = "external_actions.contract.toml"',
        "",
        "[storage]",
        f'db = "var/db/services/{s}.db"',
        "",
    ]
    for f in feed_list:
        fname = f["name"]
        ffmt = f.get("format", "jsonl")
        fschema = f.get("schema", f"{s}.{fname}.v1")
        lines += [
            "[[feeds]]",
            f'name = "{fname}"',
            f'version = {int(f.get("version", 1))}',
            f'format = "{ffmt}"',
            f'schema = "{fschema}"',
            'access = "read_only"',
            f'path = "data/feeds/{fname}.{ffmt}"',
            "",
        ]
    return "\n".join(lines)


def render_genome_toml(kind: str, slug: str, *, external_ns: Iterable[str] = ("holding",)) -> str:
    _ = slug
    ext = "[" + ", ".join(f'"{x}"' for x in external_ns) + "]"
    profile = "holon-holding" if kind == "holding" else "holon-venture"
    state_dirs = '["docs", ".", "board/packs"]' if kind == "holding" else '["docs", "."]'
    return (
        "[genome]\n"
        'modules = ["core", "records"]\n'
        "\n"
        "[relations]\n"
        f"external_ns = {ext}\n"
        "\n"
        "[typology]\n"
        f'profile = "{profile}"\n'
        "enabled = true\n"
        "\n"
        "[typology.state]\n"
        f"allowed_dirs = {state_dirs}\n"
        'canonical_files = ["docs/PROGRESS.md"]\n'
        'compile_target = "docs/PROGRESS.md"\n'
        'compile_block = "state_rollup"\n'
        "\n"
        "[code_budgets]\n"
        "enabled = true\n"
        'mode = "warn"\n'
    )


def render_thin_agents_md(kind: str, slug: str) -> str:
    manifest = f"{kind}.toml" if kind in ("venture", "service", "holding") else "holon.plugin.toml"
    return (
        f"# AGENTS.md — {slug} ({kind})\n\n"
        f"Thin cold-start pointer. Canonical config: `{manifest}`, `layout.toml`, and `genome.toml`.\n\n"
        "- Objectives: `objectives/`\n"
        "- ADRs: `adrs/`\n"
        "- Guards: `guards/`\n"
        "- External action contract (fail-closed): `external_actions.contract.toml`\n"
        "- Runtime data (gitignored): `var/`\n\n"
        "<!-- genome:begin typology_map -->\n"
        "<!-- genome:end typology_map -->\n"
    )


def render_architecture_md(kind: str, slug: str) -> str:
    return (
        f"# Architecture — {slug} ({kind})\n\n"
        "Canonical structural map compiled deterministically by `genome compile`.\n\n"
        "<!-- genome:begin structure_map -->\n"
        "<!-- genome:end structure_map -->\n"
    )


def render_progress_md(kind: str, slug: str) -> str:
    return (
        f"# Progress — {slug} ({kind})\n\n"
        "Deterministic state rollup compiled by `genome compile`.\n\n"
        "<!-- genome:begin state_rollup -->\n"
        "<!-- genome:end state_rollup -->\n"
    )


def render_lifeos_plugin_manifest() -> str:
    """Unified `holon.plugin.toml` template consolidating legacy Life-OS pieces."""
    return """# Unified Life-OS plugin manifest (consolidates departments/lifeos-ops,
# plugins/lifeos, scripts/lifeos_*.py, and tools/{lifeos_rules,notion_client,weekly_*,migrate_logbook_schema}.py).
[plugin]
name = "lifeos"
version = "0.1.0"
kind = "domain"
description = "Life-OS Notion sync, reporting, rules, and weekly rollups."
hooks = ["cli", "doctor", "schedule"]

[sources]
legacy_dept = "departments/lifeos-ops"
legacy_plugin = "plugins/lifeos"
scripts = ["scripts/lifeos_act.py", "scripts/lifeos_capture.py", "scripts/lifeos_report.py", "scripts/lifeos_review.py"]
tools = [
    "tools/lifeos_rules.py",
    "tools/notion_client.py",
    "tools/weekly_dimension_rollup.py",
    "tools/weekly_filing_pass.py",
    "tools/migrate_logbook_schema.py",
]

[config]
requires_secret_env = "NOTION_TOKEN_FILE"
external_actions = "external_actions.contract.toml"
"""


def validate_feed_contract(service_cfg: dict) -> list[str]:
    """Validate a parsed `service.toml` feed contract."""
    errors: list[str] = []
    svc = service_cfg.get("service")
    if not isinstance(svc, dict) or not svc.get("slug"):
        errors.append("missing [service].slug")
    feeds = service_cfg.get("feeds") or []
    if not isinstance(feeds, list):
        return [*errors, "[[feeds]] must be a list of tables"]
    seen: set[str] = set()
    for i, f in enumerate(feeds, 1):
        if not isinstance(f, dict):
            errors.append(f"feeds[{i}] must be a table")
            continue
        name = str(f.get("name", "")).strip()
        if not name:
            errors.append(f"feeds[{i}] missing name")
        elif name in seen:
            errors.append(f"duplicate feed name: {name}")
        seen.add(name)
        if f.get("access", "read_only") != "read_only":
            errors.append(f"feed {name}: access must be 'read_only'")
        if not isinstance(f.get("version"), int) or int(f["version"]) < 1:
            errors.append(f"feed {name}: version must be integer >= 1")
        if not str(f.get("schema", "")).strip():
            errors.append(f"feed {name}: missing schema identifier")
    return errors


def validate_service_subscriptions(venture_cfg: dict, service_registry: dict[str, dict]) -> list[str]:
    """Validate a venture's `subscribed_services` against available service feed contracts."""
    errors: list[str] = []
    subs = (venture_cfg.get("venture") or {}).get("subscribed_services") or []
    for svc_slug in subs:
        if svc_slug not in service_registry:
            errors.append(f"unknown subscribed service: {svc_slug}")
            continue
        errors.extend(f"{svc_slug}: {e}" for e in validate_feed_contract(service_registry[svc_slug]))
    return errors


def _offset_path(home: Path | str, venture_slug: str, service_slug: str, feed_name: str) -> Path:
    v = validate_slug(venture_slug)
    s = validate_slug(service_slug)
    f = validate_slug(feed_name)
    return TopologyPaths(Path(home)).var / "db" / "ventures" / f"{v}.offsets.{s}.{f}.json"


def read_consumer_offset(home: Path | str, venture_slug: str, service_slug: str,
                         feed_name: str) -> str | None:
    """Read an isolated per-venture consumer cursor for a shared-service feed."""
    p = _offset_path(home, venture_slug, service_slug, feed_name)
    if not p.is_file():
        return None
    data = json.loads(p.read_text())
    return data.get("cursor")


def write_consumer_offset(home: Path | str, venture_slug: str, service_slug: str,
                          feed_name: str, cursor: str) -> Path:
    """Persist an isolated per-venture consumer cursor for a shared-service feed."""
    p = _offset_path(home, venture_slug, service_slug, feed_name)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({
        "venture": venture_slug,
        "service": service_slug,
        "feed": feed_name,
        "cursor": str(cursor),
    }, indent=2) + "\n")
    tmp.replace(p)
    return p


def _init_git_repo(path: Path) -> None:
    if (path / ".git").exists():
        return
    subprocess.run(["git", "init", "-q"], cwd=path, check=True, capture_output=True)


def _write_if_missing(path: Path, content: str) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)


def _install_blueprint(repo: Path, kind: str) -> None:
    """Install the canonical Phase 3 architecture blueprint into `genome/kinds/`."""
    bp_dir = Path(__file__).resolve().parents[2] / "graph" / "blueprints"
    if kind == "holding":
        src = bp_dir / "holding-architecture.toml"
        dest = repo / "genome" / "kinds" / "010-holding-architecture.toml"
    elif kind in ("venture", "service"):
        src = bp_dir / "venture-architecture.toml"
        dest = repo / "genome" / "kinds" / "010-venture-architecture.toml"
    else:
        return
    if src.is_file() and not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")


def _compile_scaffold_docs(repo: Path) -> None:
    """Pre-compile marker zones so newly scaffolded repos pass `genome compile --check` immediately."""
    try:
        from holon.capabilities import kb as _kb
        _kb.compile_docs(repo)
    except Exception:
        pass


def _scaffold_common(repo: Path, kind: str, slug: str, *, init_git: bool = True) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    for sub in REPO_SUBDIRS:
        (repo / sub).mkdir(parents=True, exist_ok=True)
    for sub in ("docs", "archive"):
        (repo / sub).mkdir(parents=True, exist_ok=True)
    _write_if_missing(repo / ".gitignore", CANONICAL_GITIGNORE)
    _write_if_missing(
        repo / "external_actions.contract.toml",
        EXTERNAL_ACTIONS_CONTRACT_STUB.replace('repo = ""', f'repo = "{slug}"', 1),
    )
    _write_if_missing(repo / "layout.toml", render_default_layout_toml(kind, slug))
    _write_if_missing(repo / "AGENTS.md", render_thin_agents_md(kind, slug))
    _write_if_missing(repo / "docs" / "ARCHITECTURE.md", render_architecture_md(kind, slug))
    _write_if_missing(repo / "docs" / "PROGRESS.md", render_progress_md(kind, slug))
    ext_ns = () if kind == "holding" else ("holding", "service:opportunity-recon")
    _write_if_missing(repo / "genome.toml", render_genome_toml(kind, slug, external_ns=ext_ns))
    _install_blueprint(repo, kind)
    if init_git:
        _init_git_repo(repo)


def init_workspace(home: Path | str, *, org_name: str = "holon-holding",
                   init_git: bool = True) -> dict:
    """Create the canonical Hybrid Holding-Company skeleton under `home`."""
    paths = TopologyPaths(Path(home))
    for sub in VAR_SUBDIRS:
        (paths.var / sub).mkdir(parents=True, exist_ok=True)
    for d in (paths.ventures, paths.services, paths.plugins, paths.archive):
        d.mkdir(parents=True, exist_ok=True)
    _scaffold_common(paths.holding, "holding", "holding", init_git=init_git)
    for sub in (paths.goal_pipeline, paths.board_packs):
        sub.mkdir(parents=True, exist_ok=True)
    _write_if_missing(paths.holding_toml, render_holding_toml(org_name))
    _write_if_missing(paths.shared_registry_toml, render_shared_registry_toml())
    _write_if_missing(paths.roster_toml, "[roster]\nversion = 1\n")
    _compile_scaffold_docs(paths.holding)
    return {"home": str(paths.home), "mode": paths.mode, "holding": str(paths.holding)}


def scaffold_venture(home: Path | str, slug: str, *,
                     subscribed_services: Iterable[str] = (),
                     init_git: bool = True) -> Path:
    """Create a canonical venture repo under `$HOLON_HOME/ventures/<slug>/`."""
    paths = TopologyPaths(Path(home))
    repo = paths.venture(slug)
    _scaffold_common(repo, "venture", validate_slug(slug), init_git=init_git)
    _write_if_missing(repo / "venture.toml", render_venture_toml(slug, subscribed_services=subscribed_services))
    paths.media(slug).mkdir(parents=True, exist_ok=True)
    upsert_registry_slug(paths.home, "ventures", slug)
    _compile_scaffold_docs(repo)
    return repo


def scaffold_service(home: Path | str, slug: str, *,
                     feeds: Iterable[dict] = (),
                     init_git: bool = True) -> Path:
    """Create a canonical shared-service repo under `$HOLON_HOME/services/<slug>/`."""
    paths = TopologyPaths(Path(home))
    repo = paths.service(slug)
    _scaffold_common(repo, "service", validate_slug(slug), init_git=init_git)
    svc_text = render_service_toml(slug, feeds=feeds)
    _write_if_missing(repo / "service.toml", svc_text)
    upsert_registry_slug(paths.home, "services", slug)
    parsed = tomllib.loads((repo / "service.toml").read_text())
    for f in parsed.get("feeds") or []:
        fp = repo / str(f.get("path", ""))
        if fp.name:
            fp.parent.mkdir(parents=True, exist_ok=True)
            fp.touch(exist_ok=True)
    _compile_scaffold_docs(repo)
    return repo


def workspace_status(home: Path | str) -> dict:
    """Return a read-only summary of workspace layout mode, repos, and shards."""
    paths = TopologyPaths(Path(home))
    repos = {ns: str(p) for ns, p in paths.all_repos().items()}
    dbs = sorted(str(p.relative_to(paths.home)) for p in paths.db_dir.rglob("*.db")) if paths.db_dir.is_dir() else []
    return {
        "home": str(paths.home),
        "mode": paths.mode,
        "repos": repos,
        "repo_count": len(repos),
        "shards": dbs,
        "shard_count": len(dbs),
    }

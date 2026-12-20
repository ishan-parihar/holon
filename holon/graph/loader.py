"""Read-only federated workspace graph loader.

Layer: L1 (`holon.graph.loader`, imports only `holon.core`, `holon.capabilities.kb`, stdlib).

Uses `holon.capabilities.kb.federate_workspace_graphs` (SQLite URI `mode=ro`) when
`.genome/index.db` exists, enriches entity attributes from markdown frontmatter, and
falls back to direct read-only frontmatter parsing for freshly scaffolded/unindexed
repos. Also scans `scripts/*.py` and `processes/*` on disk so unregistered shadow
artifacts are visible to orphan-drift checks.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

from holon.capabilities import kb
from holon.core.topology import TopologyPaths, layout_mode
from holon.graph.adr_normalize import split_frontmatter
from holon.graph.models import DiskArtifact, GraphEdge, GraphNode, WorkspaceGraph

_ID_PREFIX_KIND: tuple[tuple[str, str], ...] = (
    ("KPI-", "probe"),
    ("OB-", "objective"),
    ("RK-", "risk"),
    ("AD-", "adr"),
    ("TL-", "telos"),
    ("AX-", "axis"),
    ("DV-", "drive"),
    ("ER-", "eros"),
    ("VC-", "vector"),
    ("IN-", "initiative"),
    ("P-", "process"),
    ("PR-", "process"),
    ("G-", "guard"),
)

_DIR_DEFAULT_KIND: dict[str, str] = {
    "objectives/probes": "probe",
    "objectives/risks": "risk",
    "objectives": "objective",
    "processes": "process",
    "adrs": "adr",
    "guards": "guard",
    "goal-pipeline/telos": "telos",
    "goal-pipeline/axes": "axis",
    "goal-pipeline/drives": "drive",
    "goal-pipeline/eros": "eros",
    "goal-pipeline/vectors": "vector",
    "goal-pipeline/initiatives": "initiative",
}

_KNOWN_RELATIONS: frozenset[str] = frozenset({
    "decomposes_from", "decomposed_into", "aligns_to",
    "enacts", "enacted_by", "constrained_by", "constrains",
    "guarded_by", "guards", "enforced_by", "enforces",
    "consumes_feed", "measures", "measured_by",
    "threatens", "threatened_by", "mitigated_by", "mitigates",
    "compounds", "compounded-by", "moves", "moved-by",
    "serves", "served-by", "motivated-by", "motivates",
    "operated-through", "operates", "channels-into", "channels",
    "proposes", "proposed-by", "drives", "enacted-by",
    "depends_on", "requires", "blocked_by", "blocks", "enables",
    "feeds", "unblocks", "derives_from", "parent",
    # genome v3 objective/process bindings (Sprint 3 spine).
    "bound_processes", "bound_guards", "bound_adrs", "bound_objectives",
    "objective_ids", "adr_ids", "guard_ids", "child_ids",
})

_RESERVED_FM: frozenset[str] = frozenset({"id", "kind", "state", "status", "title", "relations", "links"})
_KV_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$")
_LIST_ITEM_RE = re.compile(r"^\s*-\s+(.*)$")
_SHARED_UTIL_RE = re.compile(r"^\s*#\s*shared_util\s*:\s*true\b", re.IGNORECASE | re.MULTILINE)
_DEPRECATED_RE = re.compile(r"^\s*#\s*deprecated\s*:\s*true\b", re.IGNORECASE | re.MULTILINE)
_HEADING_RE = re.compile(r"^#\s+(.+)$", re.MULTILINE)


def _strip_quotes(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        return s[1:-1]
    return s


def _parse_scalar_or_list(raw: str) -> Any:
    s = raw.strip()
    if not s:
        return ""
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_strip_quotes(part) for part in inner.split(",") if part.strip()]
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    return _strip_quotes(s)


def _parse_frontmatter(text: str) -> tuple[dict[str, Any], dict[str, list[str]], str]:
    """Parse flat YAML-like frontmatter with optional `relations:`/`links:` nested mapping."""
    fm, body = split_frontmatter(text)
    if fm is None:
        return {}, {}, text
    data: dict[str, Any] = {}
    relations: dict[str, list[str]] = {}
    section: str | None = None
    active_rel_key: str | None = None
    active_list_key: str | None = None

    for raw_line in fm.splitlines():
        if not raw_line.strip() or raw_line.lstrip().startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        stripped = raw_line.strip()

        if indent == 0:
            section = None
            active_rel_key = None
            active_list_key = None
            m = _KV_RE.match(stripped)
            if not m:
                continue
            key, val = m.group(1), m.group(2)
            canon_key = key.lower() if key in ("ID", "Title", "Status", "State", "Binding", "Waiver", "Falsifier", "Date", "Description") else key
            if canon_key in ("relations", "links") and not val.strip():
                section = canon_key
                continue
            parsed = _parse_scalar_or_list(val)
            if canon_key in _KNOWN_RELATIONS:
                # Genome lint reads relations as flat comma-separated scalars
                # (`rel: "A,B"`); bracket lists `[A, B]` also parse. Split both
                # forms on commas — entity ids never contain commas.
                if isinstance(parsed, list):
                    items = [str(x) for x in parsed]
                elif parsed not in ("", None):
                    items = [str(parsed)]
                else:
                    items = []
                for item in items:
                    for part in str(item).split(","):
                        part = part.strip()
                        if part:
                            relations.setdefault(canon_key, []).append(part)
                if not items:
                    active_list_key = canon_key
            else:
                data[canon_key] = parsed
                if parsed == "":
                    active_list_key = canon_key
            continue

        # Indented line
        if section in ("relations", "links"):
            lm = _LIST_ITEM_RE.match(raw_line)
            if lm and active_rel_key:
                val = _strip_quotes(lm.group(1))
                if val:
                    relations.setdefault(active_rel_key, []).append(val)
                continue
            m = _KV_RE.match(stripped)
            if m:
                rkey, rval = m.group(1), m.group(2)
                active_rel_key = rkey
                parsed = _parse_scalar_or_list(rval)
                if isinstance(parsed, list):
                    relations.setdefault(rkey, []).extend(str(x) for x in parsed if str(x).strip())
                elif parsed not in ("", None):
                    relations.setdefault(rkey, []).append(str(parsed))
            continue

        lm = _LIST_ITEM_RE.match(raw_line)
        if lm and active_list_key:
            val = _strip_quotes(lm.group(1))
            if active_list_key in _KNOWN_RELATIONS:
                if val:
                    relations.setdefault(active_list_key, []).append(val)
            else:
                cur = data.get(active_list_key)
                if not isinstance(cur, list):
                    data[active_list_key] = []
                if val:
                    data[active_list_key].append(val)

    return data, relations, body


def _infer_kind(eid: str, rel_path: str, explicit_kind: Any) -> str:
    if explicit_kind and str(explicit_kind).strip():
        return str(explicit_kind).strip()
    norm = rel_path.replace("\\", "/")
    for prefix, kind in _DIR_DEFAULT_KIND.items():
        if norm.startswith(prefix + "/") or norm == prefix:
            return kind
    upper = eid.upper()
    for pfx, kind in _ID_PREFIX_KIND:
        if upper.startswith(pfx):
            return kind
    return "entity"


def _qualify_target(ns: str, target: str, known_ns: set[str]) -> tuple[str, bool]:
    t = target.strip()
    if ":" in t:
        prefix, _, _ = t.rpartition(":")
        # Any `holding:*`, `service:*`, `venture:*`, `plugin:*`, or known ns prefix is qualified.
        is_cross = prefix != ns
        return t, is_cross
    return f"{ns}:{t}", False


def _iter_entity_files(repo_root: Path) -> list[tuple[str, Path]]:
    out: list[tuple[str, Path]] = []
    scan_dirs = [
        "objectives",
        "processes",
        "adrs",
        "guards",
        "goal-pipeline/telos",
        "goal-pipeline/axes",
        "goal-pipeline/drives",
        "goal-pipeline/eros",
        "goal-pipeline/vectors",
        "goal-pipeline/initiatives",
    ]
    seen: set[Path] = set()
    for sub in scan_dirs:
        base = repo_root / sub
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*.md")):
            rp = p.resolve()
            if rp in seen or p.name.upper() in ("README.MD", "INDEX.MD"):
                continue
            seen.add(rp)
            out.append((str(p.relative_to(repo_root)).replace("\\", "/"), p))
    return out


def _scan_disk_artifacts(ns: str, repo_root: Path) -> list[DiskArtifact]:
    artifacts: list[DiskArtifact] = []
    scripts_dir = repo_root / "scripts"
    if scripts_dir.is_dir():
        for p in sorted(scripts_dir.glob("*.py")):
            name = p.name
            if name == "__init__.py" or name.startswith("_") or name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py":
                continue
            head = p.read_text(encoding="utf-8", errors="replace")[:1024]
            artifacts.append(DiskArtifact(
                ns=ns,
                rel_path=f"scripts/{name}",
                abs_path=p,
                artifact_kind="script",
                shared_util=bool(_SHARED_UTIL_RE.search(head)),
                deprecated=bool(_DEPRECATED_RE.search(head)),
            ))
    sched_dir = repo_root / "schedules"
    if sched_dir.is_dir():
        for p in sorted(sched_dir.iterdir()):
            if p.is_file() and p.suffix in (".toml", ".json", ".md"):
                artifacts.append(DiskArtifact(
                    ns=ns,
                    rel_path=f"schedules/{p.name}",
                    abs_path=p,
                    artifact_kind="schedule",
                ))
    proc_dir = repo_root / "processes"
    if proc_dir.is_dir():
        for p in sorted(proc_dir.glob("*.toml")):
            try:
                data = tomllib.loads(p.read_text(encoding="utf-8"))
            except Exception:
                data = {}
            artifacts.append(DiskArtifact(
                ns=ns,
                rel_path=f"processes/{p.name}",
                abs_path=p,
                artifact_kind="process",
                shared_util=bool(data.get("shared_util")),
                deprecated=bool(str(data.get("state", "")).lower() in ("deprecated", "retired")),
            ))
    return artifacts


def select_repos(home: Path | str, *, venture: str | None = None, scope: str | None = None) -> dict[str, Path]:
    """Select `{namespace: path}` repos read-only for `home`."""
    root = Path(home)
    paths = TopologyPaths(root)
    if layout_mode(root) == "multi_repo":
        repos = paths.all_repos()
    elif (root / "genome.toml").is_file():
        repos = {"local": root}
    else:
        repos = {}
    if venture:
        key = f"venture:{venture}" if f"venture:{venture}" in repos else (
            f"service:{venture}" if f"service:{venture}" in repos else venture
        )
        return {k: v for k, v in repos.items() if k in (key, "holding") or k.startswith("service:")}
    if scope:
        return {k: v for k, v in repos.items() if k == scope or k == "holding"}
    return repos


def load_workspace_graph(
    home: Path | str,
    *,
    venture: str | None = None,
    scope: str | None = None,
) -> WorkspaceGraph:
    """Load the federated workspace graph strictly read-only."""
    root = Path(home)
    repos = select_repos(root, venture=venture, scope=scope)
    known_ns = set(repos.keys())
    graph = WorkspaceGraph(home=root, repos=repos)

    indexed = {ns: p for ns, p in repos.items() if (p / ".genome" / "index.db").is_file()}
    unindexed = [ns for ns in sorted(repos) if ns not in indexed]
    graph.missing_indexes = unindexed

    fed_entities: dict[str, dict[str, Any]] = {}
    fed_edges: list[dict[str, Any]] = []
    if indexed:
        fed = kb.federate_workspace_graphs(indexed)
        fed_entities = fed.get("entities") or {}
        fed_edges = fed.get("edges") or []
        graph.loader_notes.append(f"federated {len(indexed)} indexed repo(s) via mode=ro")

    # Parse markdown frontmatter read-only across all selected repos (enriches indexed + loads unindexed).
    seen_edges: set[tuple[str, str, str]] = set()
    for ns in sorted(repos):
        repo_root = repos[ns]
        for rel_path, md_path in _iter_entity_files(repo_root):
            text = md_path.read_text(encoding="utf-8", errors="replace")
            data, relations, body = _parse_frontmatter(text)
            if not data and not relations:
                continue
            eid = str(data.get("id") or md_path.stem).strip()
            if not eid:
                continue
            qid = f"{ns}:{eid}"
            kind = _infer_kind(eid, rel_path, data.get("kind"))
            state = str(data.get("state") or data.get("status") or "draft").strip().lower()
            title = str(data.get("title") or "").strip()
            if not title:
                hm = _HEADING_RE.search(body)
                title = hm.group(1).strip() if hm else eid
            fields = {k: v for k, v in data.items() if k not in _RESERVED_FM}
            graph.entities[qid] = GraphNode(
                id=eid,
                qid=qid,
                ns=ns,
                kind=kind,
                state=state,
                title=title,
                path=rel_path,
                fields=fields,
                relations=relations,
            )
            for rel, targets in relations.items():
                for t in targets:
                    qdst, is_cross = _qualify_target(ns, t, known_ns)
                    key = (qid, rel, qdst)
                    if key not in seen_edges:
                        seen_edges.add(key)
                        graph.edges.append(GraphEdge(
                            src=qid,
                            rel=rel,
                            dst=qdst,
                            ns=ns,
                            path=rel_path,
                            cross_repo=is_cross,
                        ))

        graph.disk_artifacts.extend(_scan_disk_artifacts(ns, repo_root))

    # Include any entity/edge present ONLY in `.genome/index.db` (e.g., jsonl stores).
    for qid, rec in fed_entities.items():
        if qid not in graph.entities:
            graph.entities[qid] = GraphNode(
                id=rec["id"],
                qid=qid,
                ns=rec["ns"],
                kind=rec["kind"],
                state=str(rec.get("state") or "").lower(),
                title=str(rec.get("title") or rec["id"]),
                path=str(rec.get("path") or ""),
            )
    for rec in fed_edges:
        key = (rec["src"], rec["rel"], rec["dst"])
        if key not in seen_edges:
            seen_edges.add(key)
            graph.edges.append(GraphEdge(
                src=rec["src"],
                rel=rec["rel"],
                dst=rec["dst"],
                ns=rec["ns"],
                path=str(rec.get("path") or ""),
                cross_repo=bool(rec.get("cross_repo")),
            ))

    if unindexed:
        graph.loader_notes.append(f"frontmatter fallback for {len(unindexed)} unindexed repo(s): {', '.join(unindexed)}")
    return graph

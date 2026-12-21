"""Knowledge bases: genome repositories for records that have a lifecycle.

Plan: docs/plans/2026-10-19-holon-knowledge-layer.md (phases K1 to K4). A knowledge base (KB) is one git repository
under $HOLON_HOME/kb/<slug>/, driven by the vendored project-genome CLI (holon/vendor/genome.py, pinned below). A KB is
bound to one department. Each verb runs under a per-KB lock, and each write is a commit by the seat that made it.
`--human` is refused here: a human-only move is made by the operator in the repository (`genome move --human`).
"""

from __future__ import annotations

import fcntl
import functools
import hashlib
import json
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from holon.core.paths import Home

GENOME = Path(__file__).resolve().parent.parent / "vendor" / "genome.py"
# The vendored CLI and the distribution's own scripts/genome are the SAME build: a KB's verbs and the
# repo's own lint must agree, or a KB can pass `holon kb run ... lint` and fail `scripts/genome lint`.
# The pin is the guard for that (a test asserts the two files are byte-identical).
# genome 2026.12.20-6 (vendored byte-identical from upstream project-genome,
# canonical repo: github agentic-systems/project-genome @ tag v2026.12.20-v3alpha1):
# adds declarative 7-class `[typology]`, Option-A deterministic `compile` (`<!-- genome:begin/end -->`
# zones + `E315` sensitive/gitignored inline refusal), reversible auto-`archive` (+ `--rollback`),
# flat-dir `categorize`, polyglot `[code_budgets]` (`W030`/`E030`), universal `E310` sensitive-file
# gate, and archive exclusion from `ask`/`context`. F1 rules (W00A/W00B, W006 date strip) are
# upstream; `scripts/genome_apply_f1.py` is deprecated (do NOT run it on this build).
# NEW in -5: opt-in schema_version=3 modules `objective` (OB001-OB009) and `dept` (PR001-PR007)
# with structured `lint --json`/`--format json` findings for dept_lint.
# LOCAL PATCH (2026-12-20, ci-green-2026-12): one same-quote f-string in `show` rewritten for
# Python 3.11 -- upstream uses PEP 701 syntax that is a SyntaxError before 3.12, and this
# distribution's CI matrix runs 3.11. Output is byte-identical; see genome.toml
# `vendored_cli_patch`. Upstream artifact sha256 was 854fa570…; the patched file pins below.
# guard: `GenomePin.test_the_recorded_version_matches_the_vendored_cli`.
GENOME_SHA256 = "4d7ea67b2593a426d820d3ee02b8f7e939aaba97c2d5de84abbcc7105a3d06bb"
READ_VERBS = ("find", "view", "ask", "wake", "show", "lint")
WRITE_VERBS = ("new", "move", "set", "link")
JSON_VERBS = ("find", "ask", "show", "new")  # the verbs with a --json form
WAKE_CAP = 1500  # chars of `genome wake` per KB in a context bundle; measured in tests/test_kb.py
SLUG = re.compile(r"^[a-z][a-z0-9-]{1,39}$")
# A KB bound to this sentinel has no department: it is the organization's own knowledge base, the
# one every employee reads and none writes (F3/F5, 2026-10-21 reachability audit).
ORG_SCOPE = "org"


class KbError(ValueError):
    pass


def _root(home: Home) -> Path:
    return home.root / "kb"


@functools.cache
def _genome() -> str:
    """The vendored CLI, refused unless it is the pinned build."""
    if hashlib.sha256(GENOME.read_bytes()).hexdigest() != GENOME_SHA256:
        raise KbError(f"{GENOME} does not match its pinned checksum; re-vendor the release")
    return str(GENOME)


def _run(cwd: Path, *argv: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, _genome(), *argv], cwd=cwd, capture_output=True, text=True)


def _git(cwd: Path, *argv: str, actor: str = "holon") -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-c", f"user.name={actor}", "-c", "user.email=holon@localhost", *argv],
                          cwd=cwd, capture_output=True, text=True)


def _commit(repo: Path, actor: str, subject: str) -> str | None:
    _git(repo, "add", "-A", "--", ".", ":(exclude).genome")
    if _git(repo, "diff", "--cached", "--quiet").returncode == 0:
        return None
    r = _git(repo, "commit", "-q", "-m", f"{subject}\n\nby {actor}", actor=actor)
    if r.returncode:
        raise KbError(f"commit failed: {r.stderr.strip()}")
    return _git(repo, "rev-parse", "--short", "HEAD").stdout.strip()


# ---------------------------------------------------------------- registry, scope, lock

def _registry(home: Home) -> dict:
    f = _root(home) / "registry.json"
    return json.loads(f.read_text()) if f.exists() else {}


def _save_registry(home: Home, reg: dict) -> None:
    _root(home).mkdir(parents=True, exist_ok=True)
    tmp = _root(home) / "registry.json.tmp"
    tmp.write_text(json.dumps(reg, indent=2, sort_keys=True) + "\n")
    tmp.replace(_root(home) / "registry.json")


def _entry(home: Home, slug: str) -> dict:
    """One KB's registry entry. A unique prefix of a slug resolves to it, so `kb run org ask "…"`
    is one call rather than a lookup plus a call (F3's second half, 2026-10-21 audit): the agent
    that wants the organization's knowledge names it the way it thinks of it, not the way the
    registry spelled it. An ambiguous prefix is refused loudly rather than picking one arbitrarily."""
    reg = _registry(home)
    if slug in reg:
        return reg[slug]
    hits = sorted(s for s in reg if s.startswith(slug))
    if len(hits) == 1:
        return reg[hits[0]]
    if len(hits) > 1:
        raise KbError(f"'{slug}' matches {len(hits)} knowledge bases: {', '.join(hits)}; name one")
    raise LookupError(f"no knowledge base {slug}")


def _may_see(k, principal, entry: dict) -> None:
    """The Chair, or an employee of the KB's department. Nothing else.

    A KB bound to no department (`dept` is null) is the organization's own knowledge base — the
    distribution's law and history, rather than one department's material. Every principal may read
    it, because a law an employee cannot read is a law it is judged against without having seen
    (F3/F5, 2026-10-21 reachability audit). It stays read-only for employees: `run` gates writes
    on `_require_seat`, and `org`-scope drafts are never permitted, so nobody but the Chair widens
    what every employee then reads.
    """
    if principal.kind == "chair":
        return
    if not entry.get("dept"):   # the organization's own KB: readable by all, writable by the Chair
        return
    if principal.kind == "employee" and k.org.employee(principal.employee_id)["dept"] == entry["dept"]:
        return
    raise PermissionError(f"this knowledge base is bound to dept {entry['dept']}")


def _require_seat(principal) -> None:
    if principal.kind not in ("chair", "employee"):
        raise PermissionError("knowledge-base drafts are for employees and the Chair")


def _require_chair(principal) -> None:
    if principal.kind != "chair":
        raise PermissionError("promoting a blueprint is the Chair's ruling")


def _is_human_flag(token: str) -> bool:
    # genome's argparse accepts any unambiguous prefix of --human (--hum), so refuse prefixes too
    name = token.split("=", 1)[0]
    return len(name) >= 3 and "--human".startswith(name)


@contextmanager
def _locked(home: Home, slug: str):
    _root(home).mkdir(parents=True, exist_ok=True)
    with (_root(home) / f".{slug}.lock").open("w") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


# ---------------------------------------------------------------- K1: seed and read

def _blueprint_ref(home: Home, name: str) -> str:
    """A catalog blueprint (promoted by the Chair), else a built-in genome blueprint."""
    if not SLUG.match(name):
        raise KbError(f"blueprint name {name!r}: lowercase letters, digits and hyphens")
    catalog = _root(home) / "_blueprints" / f"{name}.toml"
    if catalog.exists():
        return str(catalog)
    if _run(home.root, "blueprint", "show", name).returncode:
        raise KbError(f"no blueprint {name} (catalog or built-in)")
    return name


def seed(k, principal, blueprint: str, slug: str, dept_ref: str | None) -> dict:
    """Seed a KB from a blueprint. Bound to a department, or to the organization itself when
    `dept_ref` is empty — the organization's own knowledge base is readable by every employee and
    writable by no one (see `_may_see` and `run`)."""
    if not SLUG.match(slug):
        raise KbError(f"slug {slug!r}: lowercase letters, digits and hyphens")
    org_scope = not dept_ref or dept_ref == ORG_SCOPE
    dept = None if org_scope else k.org.dept(dept_ref)
    home = k.home
    if slug in _registry(home) or (_root(home) / slug).exists():
        raise KbError(f"knowledge base {slug} already exists")
    ref = _blueprint_ref(home, blueprint)
    repo = _root(home) / slug
    repo.mkdir(parents=True)
    try:
        _git(repo, "init", "-q", "-b", "main")
        r = _run(repo, "init", "--blueprint", ref)
        if r.returncode:
            raise KbError(f"genome init: {(r.stderr or r.stdout).strip()}")
        r = _run(repo, "lint")
        if r.returncode:
            raise KbError(f"genome lint: {r.stdout.strip()}")
        commit = _commit(repo, principal.actor, f"seed {slug} from {blueprint}")
    except BaseException:
        shutil.rmtree(repo, ignore_errors=True)
        raise
    reg = _registry(home)
    reg[slug] = {"dept": dept["slug"] if dept else None, "blueprint": blueprint,
                 "created": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _save_registry(home, reg)
    k.memory.add_item("org" if not dept else f"dept:{dept['slug']}", "artifact",
                      f"Knowledge base {slug} ({blueprint}), bound to "
                      f"{dept['slug'] if dept else 'the organization'}: kb/{slug}",
                      provenance=principal.actor, confidence="high")
    return {"slug": slug, "blueprint": blueprint, "dept": dept["slug"] if dept else None,
            "path": str(repo), "commit": commit}


def listing(k, principal) -> dict:
    out = {}
    for slug, e in _registry(k.home).items():
        try:
            _may_see(k, principal, e)
        except PermissionError:
            continue
        out[slug] = e
    return out


# ---------------------------------------------------------------- K2: verbs under the seat policy

def run(k, principal, slug: str, verb: str, tokens: list[str]) -> str:
    home = k.home
    entry = _entry(home, slug)
    _may_see(k, principal, entry)
    if verb in WRITE_VERBS and not entry.get("dept"):
        # the organization's KB is read by every employee and written by the Chair: a body must not
        # widen what every other body then reads as law
        _require_chair(principal)
    if verb not in READ_VERBS + WRITE_VERBS:
        raise PermissionError(f"`{verb}` is not a knowledge-base verb; use one of {READ_VERBS + WRITE_VERBS}")
    if any(_is_human_flag(t) for t in tokens):
        raise PermissionError("human-only moves are made by the operator in the repository "
                              "(genome move --human), never through holon")
    repo = _root(home) / slug
    argv = [verb, *(["--json"] if verb in JSON_VERBS else []), *tokens]
    with _locked(home, slug):
        r = _run(repo, *argv)
        if r.returncode:
            raise KbError((r.stderr or r.stdout).strip() or f"genome {verb} exited {r.returncode}")
        if verb in WRITE_VERBS:
            _commit(repo, principal.actor, f"{verb} {' '.join(tokens)}".rstrip())
    return r.stdout


# ---------------------------------------------------------------- K3: drafts and the catalog

def _drafts(home: Home) -> Path:
    return _root(home) / "_drafts" / "blueprints"


def _check(home: Home, ref: str | Path) -> dict:
    r = _run(home.root, "blueprint", "check", str(ref))
    lines = [ln for ln in (r.stdout + r.stderr).splitlines() if ln.strip()]
    return {"pass": r.returncode == 0, "message": lines[-1] if lines else ""}


def draft(k, principal, name: str, base: str) -> dict:
    """Write a draft blueprint from a base, named `name`. It seeds nothing until the Chair promotes it."""
    _require_seat(principal)
    for n in (name, base):
        if not SLUG.match(n):
            raise KbError(f"blueprint name {n!r}: lowercase letters, digits and hyphens")
    r = _run(k.home.root, "blueprint", "show", base, "--toml")
    if r.returncode:
        raise KbError(f"no blueprint {base}")
    body, n = re.subn(r'^name = "[^"]*"', f'name = "{name}"', r.stdout, count=1, flags=re.M)
    if n != 1:
        raise KbError(f"base {base} has no [blueprint] name line")
    path = _drafts(k.home) / f"{name}.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    return {"draft": name, "file": str(path), **_check(k.home, path)}


def check(k, principal, name: str) -> dict:
    _require_seat(principal)
    home = k.home
    for f in (_drafts(home) / f"{name}.toml", _root(home) / "_blueprints" / f"{name}.toml"):
        if f.exists():
            return {"blueprint": name, "file": str(f), **_check(home, f)}
    return {"blueprint": name, **_check(home, name)}


def promote(k, principal, name: str) -> dict:
    _require_chair(principal)
    home = k.home
    f = _drafts(home) / f"{name}.toml"
    if not f.exists():
        raise LookupError(f"no draft {name}")
    if _run(home.root, "blueprint", "show", name).returncode == 0:
        raise KbError(f"{name} is a built-in blueprint name")
    res = _check(home, f)
    if not res["pass"]:
        raise KbError(f"draft {name} does not pass genome blueprint check: {res['message']}")
    cat = _root(home) / "_blueprints"
    cat.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(f, cat / f"{name}.toml")
    return {"promoted": name, "file": str(cat / f"{name}.toml")}


# ---------------------------------------------------------------- K4: context

def routing(home: Home) -> list[dict]:
    """One row per registered KB for the context bundle's routing map: slug, scope binding,
    blueprint, and whether its `.genome/index.db` exists (an unindexed KB answers `ask`
    but not `ask --index`, which is what `search` below calls)."""
    rows = []
    for slug, e in sorted(_registry(home).items()):
        repo = _root(home) / slug
        rows.append({"slug": slug, "dept": e.get("dept") or ORG_SCOPE,
                     "blueprint": e.get("blueprint", ""),
                     "indexed": (repo / ".genome" / "index.db").exists()})
    return rows


def _ask_index(repo: Path, query: str, timeout: int = 20) -> dict | None:
    """`genome ask --index --json` in one KB, or None on any failure — a broken index is a
    missing hit, never a dead brief."""
    try:
        r = subprocess.run([sys.executable, _genome(), "ask", "--index", "--json", query],
                           cwd=repo, capture_output=True, text=True, timeout=timeout)
        if r.returncode:
            return None
        return json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return None


def search(home: Home, query: str, dept: str | None = None, k: int = 4,
           per_kb: int = 2, timeout: int = 20, workers: int = 4) -> list[dict]:
    """Task-matched `genome ask --index` hits across the organization KB and the task
    department's KBs — the nested-scope retrieval the flat 1,500-char wake cannot give.
    Read verbs only; each KB is fail-open so one corrupt index cannot starve the rest.

    The per-KB `genome ask` subprocesses run on a bounded pool (`workers`), not serially:
    measured wave B, N registered KBs meant up to N × `timeout` seconds inside every
    context compile — at 10 KBs a single slow index could hold a brief for three minutes.
    Pool width 4 keeps the fan-out bounded while collapsing the wall clock to roughly
    ceil(N/4) × timeout worst case; hits are emitted in registry order so the list stays
    deterministic."""
    from concurrent.futures import ThreadPoolExecutor
    cands: list[tuple[str, Path, object]] = []
    for slug, e in sorted(_registry(home).items()):
        bound = e.get("dept")
        if bound and bound != dept:
            continue
        repo = _root(home) / slug
        if (repo / "genome.toml").exists():
            cands.append((slug, repo, bound))
    if not cands:
        return []
    docs: dict[str, dict | None] = {}
    with ThreadPoolExecutor(max_workers=max(1, min(workers, len(cands)))) as pool:
        futs = {pool.submit(_ask_index, repo, query, timeout): slug
                for slug, repo, _bound in cands}
        for fut, slug in futs.items():
            try:
                docs[slug] = fut.result()
            except Exception:
                docs[slug] = None
    hits: list[dict] = []
    for slug, _repo, bound in cands:
        doc = docs.get(slug)
        if not doc:
            continue
        scope = ORG_SCOPE if not bound else bound
        for h in (doc.get("hits") or [])[:per_kb]:
            hits.append({"kb": slug, "scope": scope, "kind": "section",
                         "where": f"{h.get('path')}:{h.get('start')}-{h.get('end')}",
                         "text": (h.get("heading") or "")[:120]})
        for en in (doc.get("entities") or [])[:1]:
            nbs = ", ".join(str(n.get("other")) for n in (en.get("neighbors") or [])[:3])
            hits.append({"kb": slug, "scope": scope, "kind": "entity", "where": en["id"],
                         "text": f"[{en.get('kind', '?')}] {en.get('title', '')[:100]}"
                                 + (f" — linked: {nbs}" if nbs else "")})
        if len(hits) >= k:
            break
    return hits[:k]


def wake_for_dept(home: Home, dept: str, cap: int = WAKE_CAP) -> str:
    """`genome wake` of each KB bound to a department, each cut to `cap` chars."""
    parts = []
    for slug, e in sorted(_registry(home).items()):
        if e["dept"] == dept and (_root(home) / slug / "genome.toml").exists():
            text = _run(_root(home) / slug, "wake").stdout.strip()
            parts.append(f"### kb/{slug}\n{text[:cap]}")
    return "\n\n".join(parts)

def wake_for_org(home: Home, cap: int = WAKE_CAP) -> str:
    """`genome wake` of each organization-scope KB, cut to `cap` chars.

    This is the orientation the distribution already computes for free — its register's open items
    and its own health — and it was absent from every employee's brief (F6, 2026-10-21
    reachability audit): a body working in this repository could not see what this repository knew
    about its own state, in the same place it saw its department's.
    """
    parts = []
    for slug, e in sorted(_registry(home).items()):
        if not e.get("dept") and (_root(home) / slug / "genome.toml").exists():
            text = _run(_root(home) / slug, "wake").stdout.strip()
            parts.append(f"### kb/{slug}\n{text[:cap]}")
    return "\n\n".join(parts)


def open_index_ro(repo_root: str | Path):
    """Open `<repo_root>/.genome/index.db` strictly read-only (stdlib URI `mode=ro`)."""
    import sqlite3
    import urllib.parse

    db_path = Path(repo_root) / ".genome" / "index.db"
    if not db_path.is_file():
        raise FileNotFoundError(f"genome index not found: {db_path}")
    encoded = urllib.parse.quote(str(db_path.resolve()), safe="/")
    conn = sqlite3.connect(f"file:{encoded}?mode=ro", uri=True, timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def federate_workspace_graphs(repo_map: dict[str, str | Path]) -> dict:
    """In-process read-only federation across multiple workspace genome repos.

    Never writes into any repository's `.genome/index.db`. Mirrors the contract of
    upstream `project_genome.federation.federate_graph` using stdlib only (Law 1).
    """
    known_ns = set(repo_map.keys())
    entities: dict[str, dict] = {}
    local_ids_by_ns: dict[str, set[str]] = {}
    raw_edges: list[tuple[str, str, str, str, str]] = []
    missing_indexes: list[str] = []

    for ns in sorted(known_ns):
        root = Path(repo_map[ns])
        local_ids: set[str] = set()
        try:
            conn = open_index_ro(root)
        except FileNotFoundError:
            missing_indexes.append(ns)
            local_ids_by_ns[ns] = local_ids
            continue
        try:
            for row in conn.execute("SELECT id, kind, state, title, path FROM ent"):
                eid = row["id"]
                qid = f"{ns}:{eid}"
                local_ids.add(eid)
                entities[qid] = {
                    "id": eid,
                    "qid": qid,
                    "ns": ns,
                    "kind": row["kind"],
                    "state": row["state"],
                    "title": row["title"],
                    "path": row["path"],
                }
            for row in conn.execute("SELECT src, rel, dst, path FROM edges"):
                raw_edges.append((ns, row["src"], row["rel"], row["dst"], row["path"]))
        finally:
            conn.close()
        local_ids_by_ns[ns] = local_ids

    edges: list[dict] = []
    cross_repo_edges: list[dict] = []
    dangling_refs: list[dict] = []
    reverse_deps: dict[str, list[dict]] = {}
    connected: set[str] = set()

    for ns, src, rel, dst, path in raw_edges:
        qsrc = src if (":" in src and src.rpartition(":")[0] in known_ns) else f"{ns}:{src}"
        if ":" in dst:
            prefix, _, _ = dst.rpartition(":")
            qdst = dst
            is_cross = prefix != ns
        else:
            qdst = f"{ns}:{dst}"
            is_cross = False
        rec = {"src": qsrc, "rel": rel, "dst": qdst, "ns": ns, "path": path, "cross_repo": is_cross}
        edges.append(rec)
        connected.add(qsrc)
        connected.add(qdst)
        if is_cross:
            cross_repo_edges.append(rec)
        if qdst not in entities:
            dangling_refs.append(rec)
        reverse_deps.setdefault(qdst, []).append({"rel": rel, "src": qsrc, "ns": ns})

    return {
        "repos": sorted(known_ns),
        "missing_indexes": missing_indexes,
        "entities": entities,
        "edges": edges,
        "cross_repo_edges": cross_repo_edges,
        "dangling_refs": dangling_refs,
        "reverse_deps": reverse_deps,
        "orphans": sorted(qid for qid in entities if qid not in connected),
    }


# ---------------------------------------------------------------- Phase 10B: genome 2026.12.20-1 wrappers

def _run_genome_json(repo: Path | str, argv: list[str], *, timeout: int = 30) -> dict:
    """Invoke the pinned vendored genome CLI inside `repo` and parse JSON or return structured text."""
    cwd = Path(repo)
    r = subprocess.run([sys.executable, _genome(), *argv], cwd=cwd, capture_output=True, text=True, timeout=timeout)
    out = (r.stdout or "").strip()
    err = (r.stderr or "").strip()
    parsed = None
    if out:
        try:
            parsed = json.loads(out)
        except json.JSONDecodeError:
            parsed = None
    return {
        "ok": r.returncode == 0,
        "returncode": r.returncode,
        "stdout": out,
        "stderr": err,
        "data": parsed,
    }


def compile_docs(repo: Path | str, *, check: bool = False, dry_run: bool = False) -> dict:
    """Run vendored `genome compile` (`--check`, `--dry-run`, `--json`) on `repo`."""
    argv = ["compile", "--json"]
    if check:
        argv.append("--check")
    if dry_run:
        argv.append("--dry-run")
    return _run_genome_json(repo, argv)


def archive_docs(repo: Path | str, *, apply: bool = False, dry_run: bool = False,
                 rollback: str | None = None) -> dict:
    """Run vendored `genome archive` (`--apply`, `--dry-run`, `--rollback <id|last>`) on `repo`."""
    argv = ["archive"]
    if rollback:
        argv.extend(["--rollback", str(rollback)])
    elif apply:
        argv.append("--apply")
    elif dry_run:
        argv.append("--dry-run")
    else:
        argv.append("--dry-run")
    return _run_genome_json(repo, argv)


def categorize_docs(repo: Path | str, *, target_dir: str | None = None,
                    apply: bool = False, dry_run: bool = False) -> dict:
    """Run vendored `genome categorize` (`--dir`, `--apply`, `--dry-run`, `--json`) on `repo`."""
    argv = ["categorize", "--json"]
    if target_dir:
        argv.extend(["--dir", str(target_dir)])
    if apply:
        argv.append("--apply")
    elif dry_run:
        argv.append("--dry-run")
    else:
        argv.append("--dry-run")
    return _run_genome_json(repo, argv)


def check_code_budgets(repo: Path | str) -> dict:
    """Run vendored `genome budgets --json` on `repo`."""
    return _run_genome_json(repo, ["budgets", "--json"])


def lint_typology(repo: Path | str, *, fast: bool = True) -> dict:
    """Run vendored `genome lint --json` (checks typology + E310 + code budgets) on `repo`."""
    argv = ["lint", "--json"]
    if fast:
        argv.append("--fast")
    return _run_genome_json(repo, argv)


def ask_repo(repo: Path | str, query: str, *, include_archive: bool = False) -> dict:
    """Run vendored `genome ask --json` on `repo`, excluding archive unless `include_archive=True`."""
    argv = ["ask", "--json"]
    if include_archive:
        argv.append("--include-archive")
    argv.append(query)
    return _run_genome_json(repo, argv)


def context_repo(repo: Path | str, query: str, *, include_archive: bool = False) -> dict:
    """Run vendored `genome context` on `repo`, excluding archive unless `include_archive=True`."""
    argv = ["context"]
    if include_archive:
        argv.append("--include-archive")
    argv.append(query)
    return _run_genome_json(repo, argv)

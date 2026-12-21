"""Department-derived lint compiler (Sprint 3 spine, Task 3.2).

Layer: L1 (`holon.integrity.dept_lint`, stdlib-only). May import `core`, `graph`,
`capabilities.kb` — NEVER `execution`. Live DB/automation state arrives as a
read-only `runtime_snapshot` dict assembled by an L2 caller (the CLI), so this
module stays a pure function of (repo files, genome lint, snapshot).

Rule sources compiled per repo scope (`holding`, `venture:<slug>`,
`service:<slug>`):

  1. `genome lint --json` (vendored CLI) — OB*/PR*/W00A/W00B/W006/... findings
     wrapped into Holon finding envelopes.
  2. `<repo>/guards/checks.toml` (fallback `<repo>/checks.toml`) — strictly
     declarative check kinds, zero `eval`/`exec`:
       file_exists, glob_nonempty, entrypoint_exists, required_frontmatter,
       forbidden_pattern, test_ref_exists, linked_objective.
  3. Active ADR guard binding — every active `adrs/*.md` must name an existing
     guard/test ref or carry an unexpired waiver.
  4. Optional `runtime_snapshot` — orphan adopted_automations/schedules and
     unlinked active tasks passed through from the L2 caller.

Finding envelope (contract):
    {severity, rule_id, scope, path, objective_id, process_id, adr_id,
     message, why, fix_hint, context_refs}
with `rule_id` namespaced `dept.<slug>.<rule>`.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import threading
import tomllib
from pathlib import Path
from typing import Any

from holon.core.topology import TopologyPaths, validate_slug

GENOME_CLI = Path(__file__).resolve().parent.parent / "vendor" / "genome.py"

_CHECK_KINDS = frozenset({
    "file_exists", "glob_nonempty", "entrypoint_exists", "required_frontmatter",
    "forbidden_pattern", "test_ref_exists", "linked_objective",
})

_FM_RE = re.compile(r"\A---\s*\n(.*?)\n---", re.DOTALL)
_KV_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$")


def scope_root(home: Path, scope: str) -> tuple[Path, str]:
    """Resolve `holding|venture:<slug>|service:<slug>|plugin:<slug>` (or a bare
    registry slug) to (repo_root, slug). Raises ValueError on unknown scopes."""
    tp = TopologyPaths(home)
    if scope == "holding":
        return tp.holding, "holding"
    if scope.startswith("venture:"):
        slug = validate_slug(scope.split(":", 1)[1])
        return tp.venture(slug), slug
    if scope.startswith("service:"):
        slug = validate_slug(scope.split(":", 1)[1])
        return tp.service(slug), slug
    if scope.startswith("plugin:"):
        slug = validate_slug(scope.split(":", 1)[1])
        return tp.plugin(slug), slug
    if scope.startswith("dept:"):
        slug = validate_slug(scope.split(":", 1)[1])
        # A dept slug may name a venture, service, or plugin; prefer venture,
        # then service, then plugin.
        for parent in (tp.venture(slug), tp.service(slug), tp.plugin(slug)):
            if parent.is_dir():
                return parent, slug
        raise ValueError(f"no venture, service or plugin repo for dept `{slug}`")
    raise ValueError(f"unknown scope `{scope}` (expected holding|venture:<slug>|service:<slug>|plugin:<slug>)")


def _finding(sev: str, rule_id: str, scope: str, *, path: str = "", message: str,
             why: str = "", fix_hint: str = "", objective_id: str = "",
             process_id: str = "", adr_id: str = "",
             context_refs: list[str] | None = None) -> dict[str, Any]:
    return {
        "severity": sev,
        "rule_id": rule_id,
        "scope": scope,
        "path": path,
        "objective_id": objective_id,
        "process_id": process_id,
        "adr_id": adr_id,
        "message": message,
        "why": why,
        "fix_hint": fix_hint,
        "context_refs": context_refs or [],
    }


# ---------------------------------------------------------------------------
# 1. genome lint --json wrapper
# ---------------------------------------------------------------------------

def _genome_sub(code: str) -> str:
    if code.startswith("OB"):
        return "ob"
    if code.startswith("PR"):
        return "pr"
    if code.startswith("AD"):
        return "adr"
    return "genome"


def _extract_record_id(text: str) -> str:
    m = re.search(r"\b(?:OB|PR|AD|P|G|TL|IN|VC|AX|DV|ER|KPI|RK)-\d+\b", text or "")
    return m.group(0) if m else ""


# Cold-scan cache: `genome lint --json` spawns a full python subprocess per
# repo (~seconds each). Sprint-8 topology/evolution cold refreshes paid it 9×
# per scan. Cache findings keyed by (repo_root, max input mtime_ns) so repeat
# scans over an unchanged repo are free; any genome-relevant write invalidates.
_GENOME_INPUT_DIRS: tuple[str, ...] = ("genome", "objectives", "processes", "guards", "adrs")
_GENOME_INPUT_FILES: tuple[str, ...] = (
    "genome.toml", "kb.toml", "checks.toml", "guards/checks.toml",
)
_GENOME_LINT_CACHE: dict[str, tuple[int, list[dict]]] = {}
_GENOME_CACHE_LOCK = threading.Lock()
_GENOME_REFRESHING: set[str] = set()


def _genome_fingerprint(repo: Path) -> int:
    """Max st_mtime_ns across genome-lint inputs (dirs walked, files stat'ed)."""
    fp = 0
    candidates = [repo / name for name in _GENOME_INPUT_FILES] + [GENOME_CLI]
    for d in _GENOME_INPUT_DIRS:
        root = repo / d
        if not root.is_dir():
            continue
        for dirpath, _dirnames, filenames in os.walk(root):
            for fn in filenames:
                candidates.append(Path(dirpath) / fn)
    for p in candidates:
        try:
            fp = max(fp, p.stat().st_mtime_ns)
        except OSError:
            continue
    return fp


def _genome_lint_compute(repo: Path, slug: str, scope: str,
                         fingerprint: int, cache_key: str) -> list[dict]:
    """The expensive half of `genome_findings`: spawn `genome lint --json`,
    wrap findings into dept envelopes, and store them under `fingerprint`."""
    try:
        r = subprocess.run(
            [sys.executable, str(GENOME_CLI), "lint", "--json"],
            cwd=str(repo), capture_output=True, text=True, timeout=120,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        out = [_finding(
            "warning", f"dept.{slug}.genome.unavailable", scope,
            message=f"genome lint could not run in `{repo}`: {exc}",
            why="Record-level lint is a required input to dept lint.",
            fix_hint="Check `holon/vendor/genome.py` is present and python3 runs it.",
        )]
        with _GENOME_CACHE_LOCK:
            _GENOME_LINT_CACHE[cache_key] = (fingerprint, out)
        return out
    try:
        doc = json.loads(r.stdout or "{}")
    except json.JSONDecodeError:
        out = [_finding(
            "warning", f"dept.{slug}.genome.unparseable", scope,
            message=f"genome lint emitted non-JSON output (exit {r.returncode})",
            why="dept_lint consumes `lint --json`; a broken contract hides all record findings.",
            fix_hint="Run `python3 holon/vendor/genome.py lint` in the repo to see the raw error.",
        )]
        with _GENOME_CACHE_LOCK:
            _GENOME_LINT_CACHE[cache_key] = (fingerprint, out)
        return out
    out: list[dict] = []
    structured = {s.get("code"): s for s in doc.get("structured") or [] if isinstance(s, dict)}
    for f in doc.get("findings") or []:
        if not isinstance(f, dict):
            continue
        code = str(f.get("code") or "")
        sev = str(f.get("severity") or "warning")
        text = str(f.get("text") or "")
        st = structured.get(code) or {}
        path = str(st.get("path") or "")
        rec_id = str(st.get("record_id") or "") or _extract_record_id(text)
        out.append(_finding(
            sev if sev in ("error", "warning", "info") else "warning",
            f"dept.{slug}.{_genome_sub(code)}.{code}", scope,
            path=path,
            message=text or code,
            why=str(st.get("why") or ""),
            fix_hint=str(st.get("fix_hint") or ""),
            objective_id=rec_id if rec_id.startswith(("OB-", "TL-", "IN-")) else "",
            process_id=rec_id if rec_id.startswith(("PR-", "P-")) else "",
            adr_id=rec_id if rec_id.startswith("AD-") else "",
            context_refs=[rec_id] if rec_id else [],
        ))
    with _GENOME_CACHE_LOCK:
        _GENOME_LINT_CACHE[cache_key] = (fingerprint, [dict(f) for f in out])
    return out


def _refresh_genome_lint_async(repo: Path, cache_key: str, slug: str,
                               scope: str) -> None:
    """Stale-while-revalidate: one daemon thread per repo recomputes the lint
    after inputs changed, so the NEXT request is fresh while THIS one served
    the last-known findings instead of paying a multi-second subprocess."""
    with _GENOME_CACHE_LOCK:
        if cache_key in _GENOME_REFRESHING:
            return
        _GENOME_REFRESHING.add(cache_key)

    def _run() -> None:
        try:
            fp = _genome_fingerprint(repo)
            _genome_lint_compute(repo, slug, scope, fp, cache_key)
        except Exception:
            pass
        finally:
            with _GENOME_CACHE_LOCK:
                _GENOME_REFRESHING.discard(cache_key)

    threading.Thread(target=_run, name=f"genome-lint-{slug}",
                     daemon=True).start()


def genome_findings(repo: Path, slug: str, scope: str) -> list[dict]:
    """Run the vendored genome CLI `lint --json` read-only and wrap findings.

    Cache policy: exact fingerprint → free; fingerprint moved but a previous
    scan exists → serve the stale findings NOW and revalidate in the
    background (cold web hits stay snappy); never scanned → compute inline.
    """
    if not (repo / "genome.toml").is_file() and not (repo / "kb.toml").is_file():
        return [_finding(
            "warning", f"dept.{slug}.genome.absent", scope,
            message=f"`{repo}` has no genome.toml/kb.toml — department lint cannot compile",
            why="Without a genome config the repo is invisible to record-level lint.",
            fix_hint="Run `genome init` or scaffold the repo config.",
        )]
    cache_key = str(repo.resolve())
    fingerprint = _genome_fingerprint(repo)
    with _GENOME_CACHE_LOCK:
        cached = _GENOME_LINT_CACHE.get(cache_key)
    if cached is not None and cached[0] == fingerprint:
        return [dict(f) for f in cached[1]]
    if cached is not None:
        _refresh_genome_lint_async(repo, cache_key, slug, scope)
        return [dict(f) for f in cached[1]]
    return _genome_lint_compute(repo, slug, scope, fingerprint, cache_key)


# ---------------------------------------------------------------------------
# 2. Declarative checks.toml (zero eval/exec)
# ---------------------------------------------------------------------------

def _load_checks(repo: Path) -> list[dict]:
    for rel in ("guards/checks.toml", "checks.toml"):
        p = repo / rel
        if p.is_file():
            try:
                data = tomllib.loads(p.read_text(encoding="utf-8"))
            except (tomllib.TOMLDecodeError, OSError):
                return []
            checks = data.get("checks")
            if isinstance(checks, list):
                return [c for c in checks if isinstance(c, dict)]
            if isinstance(checks, dict):
                out = []
                for cid, spec in checks.items():
                    if isinstance(spec, dict):
                        out.append({"id": cid, **spec})
                return out
            return []
    return []


def _frontmatter_fields(path: Path) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}
    m = _FM_RE.match(text)
    if not m:
        return {}
    fields: dict[str, str] = {}
    for line in m.group(1).splitlines():
        kv = _KV_RE.match(line.strip())
        if kv:
            fields[kv.group(1)] = kv.group(2).strip().strip('"').strip("'")
    return fields


def _symbol_exists(py_path: Path, symbol: str) -> bool:
    try:
        tree = ast.parse(py_path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, SyntaxError):
        return False
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == symbol:
            return True
    return False


def _iter_glob(repo: Path, pattern: str):
    try:
        return sorted(repo.glob(pattern))
    except (OSError, ValueError):
        return []


def _run_check(repo: Path, spec: dict, slug: str, scope: str) -> list[dict]:
    """Execute ONE declarative check spec. Returns findings (empty = pass)."""
    kind = str(spec.get("kind") or "")
    if kind not in _CHECK_KINDS:
        return [_finding(
            "warning", f"dept.{slug}.check.unknown-kind", scope,
            message=f"checks.toml entry `{spec.get('id', '?')}` has unknown kind `{kind}`",
            why="An unrecognized check kind silently enforces nothing.",
            fix_hint=f"Use one of: {', '.join(sorted(_CHECK_KINDS))}.",
        )]
    cid = str(spec.get("id") or kind)
    rid = f"dept.{slug}.check.{cid}"
    out: list[dict] = []

    def miss(msg: str, why: str, fix: str, path: str = "") -> None:
        out.append(_finding("error", rid, scope, path=path, message=msg, why=why, fix_hint=fix))

    if kind == "file_exists":
        for rel in spec.get("paths") or []:
            if not (repo / str(rel)).exists():
                miss(f"required file missing: `{rel}`",
                     "A declared invariant path does not exist; whatever it guarded is gone.",
                     f"Restore `{rel}` or update the check.", str(rel))
    elif kind == "glob_nonempty":
        pat = str(spec.get("pattern") or "")
        min_count = int(spec.get("min_count") or 1)
        hits = [p for p in _iter_glob(repo, pat) if p.is_file()]
        if len(hits) < min_count:
            miss(f"glob `{pat}` matched {len(hits)} file(s), need >= {min_count}",
                 "An empty required set means the guarded content was never produced.",
                 f"Produce at least {min_count} file(s) matching `{pat}` or relax the check.", pat)
    elif kind == "entrypoint_exists":
        rel = str(spec.get("path") or "")
        p = repo / rel
        if not p.is_file():
            miss(f"entrypoint missing: `{rel}`",
                 "A declared process entrypoint does not exist on disk.",
                 f"Restore `{rel}` or update the process record.", rel)
        elif spec.get("executable") and not (p.stat().st_mode & 0o111):
            miss(f"entrypoint not executable: `{rel}`",
                 "The check requires the executable bit; schedulers will fail to spawn it.",
                 f"chmod +x `{rel}`.", rel)
    elif kind == "required_frontmatter":
        pat = str(spec.get("glob") or "*.md")
        fields = [str(f) for f in spec.get("fields") or []]
        for p in _iter_glob(repo, pat):
            if not p.is_file():
                continue
            fm = _frontmatter_fields(p)
            missing = [f for f in fields if f not in fm or not fm[f]]
            if missing:
                rel = str(p.relative_to(repo))
                miss(f"`{rel}` missing frontmatter fields: {', '.join(missing)}",
                     "Records without required frontmatter are invisible to graph/genome consumers.",
                     f"Add {', '.join(missing)} to the frontmatter of `{rel}`.", rel)
    elif kind == "forbidden_pattern":
        pat = str(spec.get("glob") or "*")
        rx = re.compile(str(spec.get("regex") or ""))
        excludes = [str(g) for g in spec.get("exclude_globs") or []]
        for p in _iter_glob(repo, pat):
            if not p.is_file():
                continue
            rel_s = str(p.relative_to(repo))
            if any(p.match(g) or rel_s.startswith(g.rstrip("*")) for g in excludes):
                continue
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if rx.search(text):
                miss(f"forbidden pattern `{spec.get('regex')}` found in `{rel_s}`",
                     "The pattern is banned estate-wide (secrets, harness names, dead references).",
                     f"Remove the match from `{rel_s}` or add a narrow exclude_glob with justification.", rel_s)
    elif kind == "test_ref_exists":
        ref = str(spec.get("ref") or "")
        if "::" not in ref:
            miss(f"test_ref `{ref}` must be `rel/path.py::symbol`",
                 "A guard ref without a symbol cannot be verified.",
                 "Write the ref as `tests/test_x.py::test_y`.", ref)
        else:
            rel, sym = ref.split("::", 1)
            tp = repo / rel
            if not tp.is_file():
                miss(f"guard test file missing: `{rel}`",
                     "The check points at a test that no longer exists.",
                     f"Restore `{rel}` or update the ref.", rel)
            elif not _symbol_exists(tp, sym):
                miss(f"guard symbol `{sym}` not found in `{rel}`",
                     "A broken guard gives false assurance while enforcing nothing.",
                     f"Restore `{sym}` in `{rel}` or update the ref.", rel)
    elif kind == "linked_objective":
        # `objective_id`/`objective` name the OB-*/IN-*/TL-* record; the check's
        # own `id` is the rule name, so it is NOT used as the objective ref.
        oid = str(spec.get("objective_id") or spec.get("objective") or "")
        want_state = str(spec.get("require_state") or "").strip()
        found = False
        ok_state = not want_state
        for obj_dir in (repo / "objectives", repo / "goal-pipeline"):
            if not obj_dir.is_dir():
                continue
            for p in obj_dir.rglob("*.md"):
                fm = _frontmatter_fields(p)
                if fm.get("id") == oid:
                    found = True
                    if want_state and fm.get("state") == want_state:
                        ok_state = True
        if not found:
            miss(f"linked objective `{oid}` not found under objectives/ or goal-pipeline/",
                 "A check bound to a nonexistent objective enforces nothing.",
                 f"Create `{oid}` or fix the check's `id`.", oid)
        elif not ok_state:
            miss(f"linked objective `{oid}` is not in state `{want_state or '<any>'}`",
                 "The check requires a lifecycle state the record has not reached.",
                 f"Advance `{oid}` or relax `require_state`.", oid)
    return out


def checks_toml_findings(repo: Path, slug: str, scope: str) -> list[dict]:
    out: list[dict] = []
    for spec in _load_checks(repo):
        out.extend(_run_check(repo, spec, slug, scope))
    return out


# ---------------------------------------------------------------------------
# 3. ADR guard binding
# ---------------------------------------------------------------------------

def adr_guard_findings(repo: Path, slug: str, scope: str) -> list[dict]:
    """Active ADRs must bind a guard/test ref or carry an unexpired waiver."""
    from holon.graph.adr_normalize import parse_waiver_status

    adrs_dir = repo / "adrs"
    if not adrs_dir.is_dir():
        return []
    out: list[dict] = []
    for p in sorted(adrs_dir.glob("*.md")):
        fm = _frontmatter_fields(p)
        state = str(fm.get("state") or fm.get("status") or "").strip().lower()
        if state and state not in ("active", "accepted", "approved"):
            continue
        rel = str(p.relative_to(repo))
        rid = f"dept.{slug}.adr.{fm.get('id') or p.stem}"
        bound = any(
            str(fm.get(k) or "").strip()
            for k in ("guards", "guard", "enforced_by", "test", "tests", "guard_ref")
        )
        waiver_ok, waiver_issues = parse_waiver_status(fm)
        if bound:
            continue
        if any("expired" in x for x in waiver_issues):
            out.append(_finding(
                "error", rid, scope, path=rel, adr_id=str(fm.get("id") or p.stem),
                message=f"ADR `{fm.get('id') or p.stem}` has an expired waiver ({'; '.join(waiver_issues)})",
                why="An expired waiver leaves the decision silently unenforced.",
                fix_hint=f"Attach a guard/test ref in `{rel}` or renew the waiver with approval.",
                context_refs=[rel],
            ))
        elif not waiver_ok:
            out.append(_finding(
                "error", rid, scope, path=rel, adr_id=str(fm.get("id") or p.stem),
                message=f"active ADR `{fm.get('id') or p.stem}` binds no guard/test ref and has no valid waiver",
                why="Decisions without executable checks decay silently on future edits.",
                fix_hint=f"Add a `guards:`/`test:` ref or a dated `waiver` + `waiver_expires` to `{rel}`.",
                context_refs=[rel],
            ))
    return out


# ---------------------------------------------------------------------------
# 4. runtime_snapshot passthrough checks
# ---------------------------------------------------------------------------

def _scope_key(scope: str) -> str:
    """Normalize a scope spelling (`holding`, `venture:x`, `x`) for comparison."""
    s = str(scope or "").strip()
    if ":" not in s and s != "holding":
        s = f"venture:{s}"
    return s


def _dept_scope(home: Path, dept_slug: str | None) -> str:
    """Attribute a department slug to a lint scope. `executive`/empty is the
    org-level holding scope; a slug matching a venture/service repo dir gets
    that scope; anything else is treated as a venture (departments are
    venture-shaped by construction)."""
    slug = str(dept_slug or "").strip()
    if not slug or slug == "executive":
        return "holding"
    try:
        from holon.core.topology import TopologyPaths
        tp = TopologyPaths(home)
        if tp.service(slug).is_dir():
            return f"service:{slug}"
        if tp.venture(slug).is_dir():
            return f"venture:{slug}"
        if tp.plugin(slug).is_dir():
            return f"plugin:{slug}"
    except Exception:
        pass
    return f"venture:{slug}"


def _norm(s: str) -> str:
    base = s.replace("\\", "/").rsplit("/", 1)[-1]
    for suf in (".py", ".sh", ".toml", ".md"):
        if base.endswith(suf):
            base = base[: -len(suf)]
    return base.strip().lower()


def _process_names(repo: Path) -> set[str]:
    names: set[str] = set()
    for d in (repo / "processes", repo / "scripts"):
        if not d.is_dir():
            continue
        for p in d.rglob("*"):
            if p.is_file():
                names.add(_norm(p.name))
    for p in (repo / "processes").glob("*.md") if (repo / "processes").is_dir() else ():
        fm = _frontmatter_fields(p)
        for k in ("entrypoint", "entry", "id", "name"):
            if fm.get(k):
                names.add(_norm(str(fm[k])))
    return {n for n in names if n}


def runtime_findings(repo: Path, slug: str, scope: str,
                     runtime_snapshot: dict | None) -> list[dict]:
    """Orphan live automations + unlinked tasks from the caller-supplied snapshot."""
    if not runtime_snapshot:
        return []
    out: list[dict] = []
    known = _process_names(repo)
    live: list[tuple[str, str | None]] = []
    for coll in ("adopted_automations", "schedules"):
        for item in runtime_snapshot.get(coll) or ():
            if isinstance(item, str):
                live.append((item, None))
            elif isinstance(item, dict):
                name = ""
                for k in ("name", "unit", "entrypoint", "script", "command", "id", "slug"):
                    if item.get(k):
                        name = str(item[k])
                        break
                live.append((name, item.get("owner_scope")))
    seen_names: set[str] = set()
    for name, owner_scope in live:
        # Scope filter (Sprint 4.5): an automation attributed to another scope is
        # that scope's orphan to report, never this one's.
        if owner_scope and _scope_key(owner_scope) != _scope_key(scope):
            continue
        name = _norm(name)
        if name in seen_names:
            continue
        seen_names.add(name)
        # Cron-syntax fragments ("2", "@reboot", "*/5") leak in from crontab
        # backend rows; they are schedule fields, not automation names.
        if not name or len(name) < 3 or name.isdigit() or name.startswith("@") \
                or any(c in name for c in "* /"):
            continue
        if name not in known:
            out.append(_finding(
                "warning", f"dept.{slug}.runtime.orphan-automation", scope,
                message=f"live automation `{name}` matches no process/script in `{slug}`",
                why="Unlinked live automation spends quota on work nobody can trace to a goal.",
                fix_hint=f"Register `{name}` in `processes/` or retire the automation.",
                context_refs=[name],
            ))
    # C-11: one rollup finding, never a per-task wall. The old shape emitted a
    # warning PER unlinked task (the snapshot capped at 200, so a 500-task
    # backlog drowned every real error under 200 identical rows). Now: exact
    # count for this scope + a 5-id sample; `orphan-automation` stays per-item.
    unlinked_ids: list[str] = []
    for t in runtime_snapshot.get("unlinked_tasks") or ():
        if isinstance(t, dict):
            owner = t.get("owner_scope")
            if owner and _scope_key(str(owner)) != _scope_key(scope):
                continue
            tid = str(t.get("id") or "")
        else:
            tid = str(t)
        if tid:
            unlinked_ids.append(tid)
    if unlinked_ids:
        sample = unlinked_ids[:5]
        out.append(_finding(
            "warning", f"dept.{slug}.runtime.unlinked-task-summary", scope,
            message=(f"{len(unlinked_ids)} active task(s) have no objective "
                     f"binding (sample: {', '.join(sample)})"),
            why="Work without an objective cannot be prioritized against the goal stack.",
            fix_hint="Bind tasks to an OB-*/IN-* via `holon work`.",
            context_refs=sample,
        ))
    return out


# ---------------------------------------------------------------------------
# Live snapshot assembly (read-only via core.shards — still Layer 1 clean)
# ---------------------------------------------------------------------------

def build_runtime_snapshot(home: Path | str, scope: str | None = None) -> dict[str, Any]:
    """Read-only snapshot of live automations + unlinked tasks for dept lint.

    Opens the scope's shard (or the holding shard for `holding`/workspace-wide)
    via `core.shards` in `mode=ro`. Missing shards/tables degrade to empty
    lists — a fresh instance has no automations, not an error.
    """
    snap: dict[str, Any] = {
        "adopted_automations": [], "schedules": [], "run_stats": {},
        "unlinked_tasks": [],
    }
    try:
        from holon.core.shards import ShardRouter
        router = ShardRouter(Path(home))
        role, slug = "holding", None
        if scope and scope.startswith("venture:"):
            role, slug = "venture", scope.split(":", 1)[1]
        elif scope and scope.startswith("service:"):
            role, slug = "service", scope.split(":", 1)[1]
        elif scope and scope.startswith("plugin:"):
            role, slug = "plugin", scope.split(":", 1)[1]
        conn = (router.venture_db(slug, readonly=True) if role == "venture"
                else router.service_db(slug, readonly=True) if role == "service"
                else router.plugin_db(slug, readonly=True) if role == "plugin"
                else router.holding_db(readonly=True))
    except Exception:
        return snap
    try:
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        # dept_id -> slug, so every live row can be attributed to the scope that
        # owns it (Sprint 4.5: a venture's timer is the venture's orphan to
        # report, never the holding scope's).
        dept_slugs: dict[str, str] = {}
        if "departments" in tables:
            try:
                dept_slugs = {r[0]: r[1] for r in conn.execute(
                    "SELECT id, slug FROM departments")}
            except Exception:
                dept_slugs = {}
        home_p = Path(home)

        def _scope_of(dept_id) -> str:
            # Unattributed rows (NULL dept_id) are org/estate-level: they belong
            # to the holding scope, so a venture lint never inherits them.
            return _dept_scope(home_p, dept_slugs.get(dept_id))

        if "adopted_automations" in tables:
            try:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(adopted_automations)")]
                has_dept = "dept_id" in cols
                sel = "unit, purpose" + (", dept_id" if has_dept else "")
                snap["adopted_automations"] = [
                    {"unit": row[0], "purpose": row[1],
                     "owner_scope": _scope_of(row[2] if has_dept else None)}
                    for row in conn.execute(f"SELECT {sel} FROM adopted_automations")
                ]
            except Exception:
                snap["adopted_automations"] = []
        if "schedules" in tables:
            try:
                rows = [dict(zip((c[1] for c in conn.execute("PRAGMA table_info(schedules)")), row))
                        for row in conn.execute("SELECT * FROM schedules")]
                emp_dept: dict[str, str | None] = {}
                if "employees" in tables:
                    try:
                        emp_dept = {r[0]: r[1] for r in conn.execute(
                            "SELECT id, dept_id FROM employees")}
                    except Exception:
                        emp_dept = {}
                for r in rows:
                    dept_id = emp_dept.get(str(r.get("employee_id") or ""))
                    r["owner_scope"] = _scope_of(dept_id) if dept_id else None
                snap["schedules"] = rows
            except Exception:
                snap["schedules"] = []
        if "tasks" in tables:
            tcols = {r[1] for r in conn.execute("PRAGMA table_info(tasks)")}
            if "objective_id" in tcols:
                has_dept_col = "dept_id" in tcols
                sel = "id" + (", dept_id" if has_dept_col else "")
                # No LIMIT: the rollup finding reports the EXACT count, so a
                # truncated sample would under-report the backlog (C-11).
                snap["unlinked_tasks"] = [
                    {"id": row[0],
                     "owner_scope": _scope_of(row[1] if has_dept_col else None)}
                    for row in conn.execute(
                        "SELECT " + sel + " FROM tasks WHERE objective_id IS NULL "
                        "AND status NOT IN ('done','failed','cancelled')")
                ]
    except Exception:
        pass
    finally:
        try:
            conn.close()
        except Exception:
            pass
    return snap


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def lint_scope(home: Path | str, scope: str, *,
               runtime_snapshot: dict | None = None,
               run_genome: bool = True) -> dict[str, Any]:
    """Compile and run all department lint rules for one scope. Read-only."""
    home_p = Path(home)
    repo, slug = scope_root(home_p, scope)
    findings: list[dict] = []
    if run_genome:
        findings.extend(genome_findings(repo, slug, scope))
    findings.extend(checks_toml_findings(repo, slug, scope))
    findings.extend(adr_guard_findings(repo, slug, scope))
    findings.extend(runtime_findings(repo, slug, scope, runtime_snapshot))
    sev_rank = {"error": 0, "warning": 1, "info": 2}
    findings.sort(key=lambda f: (sev_rank.get(f["severity"], 3), f["rule_id"]))
    return {
        "scope": scope,
        "slug": slug,
        "repo": str(repo),
        "schema_version": _schema_version(repo),
        "counts": {
            "errors": sum(1 for f in findings if f["severity"] == "error"),
            "warnings": sum(1 for f in findings if f["severity"] == "warning"),
            "info": sum(1 for f in findings if f["severity"] == "info"),
        },
        "findings": findings,
    }


def _schema_version(repo: Path) -> int:
    cfg = repo / "genome.toml"
    if not cfg.is_file():
        return 0
    try:
        data = tomllib.loads(cfg.read_text(encoding="utf-8"))
        return int((data.get("genome") or {}).get("schema_version") or 0)
    except (tomllib.TOMLDecodeError, OSError, ValueError):
        return 0


def lint_all(home: Path | str, *, runtime_snapshot: dict | None = None,
             run_genome: bool = True) -> dict[str, Any]:
    """Lint every registered scope: holding + all ventures + services + plugins."""
    home_p = Path(home)
    tp = TopologyPaths(home_p)
    scopes = ["holding"]
    try:
        from holon.core.topology import load_registry
        reg = load_registry(home_p)
        scopes += [f"venture:{s}" for s in reg.members("ventures")]
        scopes += [f"service:{s}" for s in reg.members("services")]
        scopes += [f"plugin:{s}" for s in reg.members("plugins")]
    except Exception:
        scopes += [f"venture:{p.name}" for p in sorted(tp.ventures.glob("*")) if p.is_dir()]
        scopes += [f"service:{p.name}" for p in sorted(tp.services.glob("*")) if p.is_dir()]
        scopes += [f"plugin:{p.name}" for p in sorted(tp.plugins.glob("*")) if p.is_dir()]
    results = []
    for scope in scopes:
        try:
            results.append(lint_scope(home_p, scope, runtime_snapshot=runtime_snapshot,
                                      run_genome=run_genome))
        except (ValueError, OSError) as exc:
            results.append({"scope": scope, "error": str(exc), "findings": [],
                            "counts": {"errors": 0, "warnings": 0, "info": 0}})
    return {"home": str(home_p), "scopes": results}

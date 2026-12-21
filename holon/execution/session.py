"""`holon enter <driver>` — governed interactive session wrapper (L2).

One command turns a bare harness launch into a logged, altitude-scoped Holon
session: it compiles the Task-6.1 brief live, persists `BRIEF.md` / `brief.json`
/ `policy.json` / `session.json` under `$HOLON_HOME/var/sessions/<id>/` (never
inside a git repo), injects `HOLON_*` env the Sprint-4 `policy check-staged`
hook already reads, and on exit runs the same guardrail snapshot wall the
kernel applies to dispatched runs (`guardrail_preimage` → `_snapshot` →
`enforce_guardrail_snapshot`: patch-quarantine + byte-revert on a denied-path
tamper).

Law 2: driver launch specs live ONLY in `adapters/<driver>/driver.toml` under
`[interactive]` — this module names no harness. Law 1: stdlib only.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from holon.core import ids
from holon.core.topology import TopologyPaths

_DIST_ROOT = Path(__file__).resolve().parents[2]

BRIEF_MODES = ("file", "arg", "stdin", "none")
_PLACEHOLDERS = ("workdir", "brief_path", "brief_text", "brief_json",
                 "policy_path", "session_dir")


class EnterError(Exception):
    """A clean, operator-facing refusal (bad driver, missing spec, bad template)."""


@dataclass
class InteractiveSpec:
    driver: str
    command: str
    brief_mode: str = "file"
    env: dict = field(default_factory=dict)
    source: str = ""


def _spec_from_toml(text: str, source: str, driver: str,
                    base_env: dict | None = None) -> tuple[InteractiveSpec | None, dict]:
    """Parse one driver.toml. Returns (spec-or-None, merged static env).

    `env` merges the file's top-level `[env]` with `[interactive.env]`; values
    carrying run-scoped placeholders (`{brief_dir}`, `{run_id}`, …) mean nothing
    to an interactive session and are dropped. When `base_env` is given it is
    updated in place and returned — env accumulates ACROSS candidate files
    (adapters descriptor, then the instance's installed copy) so an installed
    driver's pinned paths reach the session too.
    """
    data = tomllib.loads(text)
    env = dict(base_env or {})
    tables = [data.get("env") or {}]
    inter_raw = data.get("interactive")
    if isinstance(inter_raw, dict):
        tables.append(inter_raw.get("env") or {})
    for table in tables:
        if isinstance(table, dict):
            env.update({str(k): str(v) for k, v in table.items()})
    env = {k: v for k, v in env.items() if "{" not in v}
    inter = inter_raw
    if not isinstance(inter, dict):
        return None, env
    command = str(inter.get("command") or "").strip()
    if not command:
        raise EnterError(f"{source}: [interactive] has no 'command'")
    mode = str(inter.get("brief_mode") or "file").strip().lower()
    if mode not in BRIEF_MODES:
        raise EnterError(f"{source}: [interactive] brief_mode must be one of {BRIEF_MODES}")
    return InteractiveSpec(driver=driver, command=command, brief_mode=mode,
                           env=dict(env), source=source), env


def load_interactive_spec(home: Path, driver: str) -> InteractiveSpec:
    """Resolve the `[interactive]` launch spec for `driver`.

    Search order: `adapters/<driver>/driver.toml` in the distribution, then the
    instance's installed `config/drivers/<driver>.toml` — the same precedence
    the run drivers use, so a re-installed adapter's pinned binary/env wins.
    Static `[env]` values accumulate across both files.
    """
    name = (driver or "").strip()
    if not name:
        raise EnterError("no driver given — `holon enter <driver>`")
    candidates = [
        _DIST_ROOT / "adapters" / name / "driver.toml",
        Path(home) / "config" / "drivers" / f"{name}.toml",
    ]
    spec = None
    env: dict = {}
    for path in candidates:
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise EnterError(f"cannot read {path}: {exc}") from exc
        found, env = _spec_from_toml(text, str(path), name, base_env=env)
        if found is not None:
            spec = found
    if spec is not None:
        spec.env = dict(env)
    if spec is None:
        interactive = []
        for p in sorted((_DIST_ROOT / "adapters").glob("*/driver.toml")) \
                if (_DIST_ROOT / "adapters").is_dir() else []:
            try:
                if "interactive" in tomllib.loads(p.read_text(encoding="utf-8")):
                    interactive.append(p.parent.name)
            except Exception:
                continue
        hint = f"; drivers with [interactive]: {', '.join(interactive)}" if interactive else ""
        raise EnterError(f"no [interactive] launch spec for driver {name!r}{hint}")
    return spec


def list_interactive_drivers(home: Path | None = None) -> list[str]:
    """Driver names that declare `[interactive]` — for `holon enter` usage errors."""
    out = []
    adir = _DIST_ROOT / "adapters"
    if adir.is_dir():
        for p in sorted(adir.glob("*/driver.toml")):
            try:
                if "interactive" in tomllib.loads(p.read_text(encoding="utf-8")):
                    out.append(p.parent.name)
            except Exception:
                continue
    return out


def _repo_root_for_scope(tp: TopologyPaths, scope: str) -> Path | None:
    """The git/workspace repo a scope lives in — the guardrail surface."""
    s = (scope or "").strip()
    if not s or s == "holding":
        return tp.holding if tp.holding.is_dir() else (tp.home if tp.home.is_dir() else None)
    if ":" in s:
        head, tail = s.split(":", 1)
        if head in ("venture", "service", "plugin"):
            prefix, slug = head, tail.split(":", 1)[0]
        else:
            # Unprefixed `<slug>:<process>` (cwd auto-detect spelling): the head
            # is the dept slug, the tail the process id.
            prefix, slug = None, head
    else:
        prefix, slug = "venture", s
    if prefix is None:
        for repo in tp.all_repos().values():
            if repo.name == slug and repo.is_dir():
                return repo
        return None
    cand = {"venture": tp.venture, "service": tp.service, "plugin": tp.plugin}.get(prefix)
    if cand is not None:
        try:
            p = cand(slug)
            return p if p.is_dir() else None
        except Exception:
            return None
    return None


def _nearest_repo(tp: TopologyPaths, path: Path) -> Path | None:
    try:
        p = path.resolve()
    except OSError:
        return None
    best = None
    for repo in tp.all_repos().values():
        try:
            r = repo.resolve()
        except OSError:
            continue
        try:
            p.relative_to(r)
        except ValueError:
            continue
        if best is None or len(r.parts) > len(best.parts):
            best = r
    return best


def _redact_env(env: dict) -> dict:
    out = {}
    for k, v in env.items():
        ku = k.upper()
        if any(t in ku for t in ("KEY", "TOKEN", "SECRET", "PASS", "CREDENTIAL")):
            out[k] = "<redacted>"
        else:
            out[k] = v
    return out


@dataclass
class EnterPlan:
    driver: str
    session_id: str
    altitude: str
    scope: str
    dept: str | None
    process_id: str | None
    workdir: Path
    guard_root: Path | None
    session_dir: Path
    brief: dict
    spec: InteractiveSpec
    argv: list[str]
    env: dict
    brief_mode: str
    started_at: str


def plan_enter(home: Path, driver: str, *,
               altitude: str | None = None, dept: str | None = None,
               process: str | None = None, scope: str | None = None,
               budget: int | None = None, cwd: str | Path | None = None,
               workdir: str | Path | None = None,
               extra_args: list[str] | None = None) -> EnterPlan:
    """Resolve everything `holon enter` needs WITHOUT writing or spawning."""
    from holon.capabilities import brief as brief_mod

    spec = load_interactive_spec(Path(home), driver)
    brief_kwargs = dict(altitude=altitude, dept=dept, process=process,
                        scope=scope, budget_chars=budget, cwd=cwd)
    brief = brief_mod.compile_brief_v2(home, **brief_kwargs)
    # Second pass with the L2 context the first pass resolved: telemetry,
    # dept reports, memory and the guardrail globs only exist once altitude
    # and scope are known (same two-phase shape as cli/brief.py).
    try:
        from holon.execution import brief_context
        ctx = brief_context.collect_brief_context(
            home,
            altitude=str(brief.get("altitude") or "ceo"),
            scope_label=str(brief.get("scope") or "holding"),
            dept_slug=brief.get("dept") or None,
            process_id=(brief.get("process_id")
                        if brief.get("altitude") == "employee" else None))
        brief = brief_mod.compile_brief_v2(home, ctx=ctx, **brief_kwargs)
    except Exception:
        pass
    alt = str(brief.get("altitude") or "ceo")
    scope_label = str(brief.get("scope") or "holding")
    proc_id = brief.get("process_id") or None
    dept_slug = brief.get("dept") or None

    tp = TopologyPaths(Path(home))
    scope_repo = _repo_root_for_scope(tp, scope_label)
    scope_repo = scope_repo if (scope_repo is not None and scope_repo.is_dir()) else None
    if workdir is not None:
        wd = Path(workdir).expanduser()
    elif scope_repo is not None:
        # The scope's repo is the governed surface: launch there even when the
        # operator's cwd is elsewhere (e.g. ~ or a sibling repo).
        wd = scope_repo
    elif cwd is not None:
        wd = Path(cwd).expanduser()
    else:
        wd = tp.home
    wd = wd.resolve() if wd.exists() else wd

    guard_root = scope_repo
    if guard_root is None and wd != tp.home:
        guard_root = _nearest_repo(tp, wd)

    session_id = f"ses_{ids.ulid()}"
    session_dir = Path(home) / "var" / "sessions" / session_id
    brief_md = str(session_dir / "BRIEF.md")
    brief_json = str(session_dir / "brief.json")
    policy_path = str(session_dir / "policy.json")

    render = {
        "workdir": str(wd),
        "session_dir": str(session_dir),
        "brief_path": brief_md,
        "brief_json": brief_json,
        "policy_path": policy_path,
        "brief_text": brief.get("markdown") or "",
    }
    argv = []
    for tok in shlex.split(spec.command):
        for key, val in render.items():
            tok = tok.replace("{" + key + "}", val)
        argv.append(tok)
    leftover = [t for t in argv if "{" in t and any(f"{{{p}}}" in t for p in _PLACEHOLDERS)]
    if leftover:
        raise EnterError(f"{spec.source}: unresolvable placeholder in argv: {leftover[0]!r}")
    argv += list(extra_args or [])

    from holon.execution import policy as pol
    env = dict(os.environ)
    env.update(spec.env)
    env.update({
        "HOLON_HOME": str(Path(home).resolve()),
        "HOLON_SESSION_ID": session_id,
        "HOLON_ACTOR_ALTITUDE": pol.canon_altitude(alt),
        "HOLON_DEPT": dept_slug or "",
        "HOLON_PROCESS": proc_id or "",
        "HOLON_BRIEF_PATH": brief_md,
        "HOLON_POLICY_PATH": policy_path,
    })

    return EnterPlan(
        driver=spec.driver, session_id=session_id, altitude=alt, scope=scope_label,
        dept=dept_slug, process_id=proc_id, workdir=wd, guard_root=guard_root,
        session_dir=session_dir, brief=brief, spec=spec, argv=argv, env=env,
        brief_mode=spec.brief_mode,
        started_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))


def _policy_doc(plan: EnterPlan) -> dict:
    from holon.execution import policy as pol
    doc = {
        "session_id": plan.session_id,
        "driver": plan.driver,
        "altitude": plan.altitude,
        "scope": plan.scope,
        "dept": plan.dept,
        "process": plan.process_id,
        "workdir": str(plan.workdir),
        "guard_root": str(plan.guard_root) if plan.guard_root else None,
        "denied_write_globs": pol.denied_write_globs(plan.altitude),
        "enforce_guardrail": plan.guard_root is not None,
    }
    if plan.altitude == "ceo":
        doc["note"] = ("kernel edits flow through the constitutional-gate worktree "
                       f"pipeline, not this checkout: {_DIST_ROOT}")
    return doc


def _append_session_log(home: Path, record: dict) -> None:
    log = Path(home) / "var" / "sessions" / "sessions.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, sort_keys=True, default=str) + "\n")


def dry_run_report(plan: EnterPlan) -> dict:
    """Everything `--dry-run` prints: resolved argv, env (secrets redacted), scope."""
    return {
        "session_id": plan.session_id,
        "driver": plan.driver,
        "altitude": plan.altitude,
        "scope": plan.scope,
        "dept": plan.dept,
        "process": plan.process_id,
        "workdir": str(plan.workdir),
        "guard_root": str(plan.guard_root) if plan.guard_root else None,
        "session_dir": str(plan.session_dir),
        "brief_chars": plan.brief.get("markdown_chars", 0),
        "budget_chars": plan.brief.get("budget_chars"),
        "brief_mode": plan.brief_mode,
        "argv": plan.argv,
        "env": _redact_env({k: v for k, v in plan.env.items()
                            if k == "HOLON_HOME" or k.startswith("HOLON_") or k in plan.spec.env}),
        "spec_source": plan.spec.source,
    }


def execute_enter(home: Path, plan: EnterPlan) -> dict:
    """Persist artifacts, run the guardrail wall around the child, log the session.

    Returns the session record appended to `sessions.jsonl`; the caller maps
    `exit_code` onto the process exit status.
    """
    from holon.execution import policy as pol
    from holon.execution.kernel_lib import _snapshot

    home = Path(home)
    sdir = plan.session_dir
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "BRIEF.md").write_text(plan.brief.get("markdown") or "", encoding="utf-8")
    (sdir / "brief.json").write_text(
        json.dumps(plan.brief, indent=2, sort_keys=True, default=str), encoding="utf-8")
    pol_doc = _policy_doc(plan)
    (sdir / "policy.json").write_text(json.dumps(pol_doc, indent=2), encoding="utf-8")

    preimage_dir = sdir / "preimage"
    quarantine_dir = sdir / "quarantine"
    pre = post = None
    scan_capped = False
    if plan.guard_root is not None:
        try:
            pol.guardrail_preimage([plan.guard_root], plan.altitude, preimage_dir)
            guard_match = pol.surface_matcher(plan.altitude)
            pre, scan_capped = _snapshot([plan.guard_root], interesting=guard_match,
                                         followlinks=False)
        except Exception:
            pre = None

    record = {
        "session_id": plan.session_id, "driver": plan.driver,
        "altitude": plan.altitude, "scope": plan.scope,
        "workdir": str(plan.workdir),
        "brief_chars": plan.brief.get("markdown_chars", 0),
        "started_at": plan.started_at,
        "ended_at": None, "exit_code": None, "duration_s": None,
        "guardrail_breaches": [], "guardrail_scan_capped": scan_capped,
    }
    (sdir / "session.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    t0 = time.monotonic()
    stdin_data = plan.brief.get("markdown") if plan.brief_mode == "stdin" else None
    try:
        cp = subprocess.run(
            plan.argv, cwd=str(plan.workdir), env=plan.env,
            input=stdin_data, text=True, check=False)
        exit_code = cp.returncode
    except FileNotFoundError:
        exit_code = 127
        record["error"] = f"executable not found: {plan.argv[0] if plan.argv else '?'}"
    except OSError as exc:
        exit_code = 126
        record["error"] = str(exc)
    record["exit_code"] = exit_code
    record["duration_s"] = round(time.monotonic() - t0, 3)
    record["ended_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    breaches = []
    if plan.guard_root is not None and pre is not None:
        try:
            post, _ = _snapshot([plan.guard_root], interesting=guard_match,
                                followlinks=False)
            breach = pol.enforce_guardrail_snapshot(
                plan.session_id, plan.altitude, pre, post,
                plan.guard_root, quarantine_dir,
                roots=[plan.guard_root], preimage_dir=preimage_dir)
            if breach:
                breaches = breach.get("violations", [])
        except Exception as exc:  # fail-closed reporting, never silent
            record["guardrail_error"] = str(exc)
            breaches = [{"path": "<snapshot>", "rule": "guardrail:error",
                         "reason": record["guardrail_error"]}]
    record["guardrail_breaches"] = breaches
    (sdir / "session.json").write_text(json.dumps(record, indent=2, default=str),
                                       encoding="utf-8")
    _append_session_log(home, record)
    return record


__all__ = [
    "BRIEF_MODES", "EnterError", "EnterPlan", "InteractiveSpec",
    "dry_run_report", "execute_enter", "list_interactive_drivers",
    "load_interactive_spec", "plan_enter",
]

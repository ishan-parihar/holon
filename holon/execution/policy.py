"""Policy.json: the per-run reach compiled at claim (boundary doc §4.3, H3+H5).

The kernel writes one policy document beside the brief. A harness may enforce it;
a harness with its own enforcement layer MUST (its adapter's posture configs are
replaced by it in phase C of the runtime plan). The document names what this run
may touch, and the budget it may spend; a call outside it is refused by the
harness and reported in `result.refusals[]` — the kernel treats refusals as
blockers (rework or escalation), never as breaches.

Compiled from the same sources the brief's "Your reach" section and the sandbox
adapters already use — [scope] (plus the department's own), the approved plan's
declared writes, and [budget]'s per-run token/cost caps — so there is exactly one
definition of a run's reach, rendered three ways (brief prose, sandbox config,
machine policy).
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

POLICY_VERSION = 1

# The commands a body in the observe posture may run. An observer's whole job is to see: it reads
# the working directory, the files its brief names and the systems it is about to change, and it
# changes none of them. Without a named list a harness that enforces policy.json has no entry to
# allow, so it falls back to its own default — which, unattended, is "refuse everything". That was
# measured on a real run (2026-10-21): the observe policy carried `commands: []`, a harness refused a
# read-only `ls` as "neither an allow entry nor a standing grant", and the kernel then read that
# refusal as a blocker on work it had merely been asked to look at.
#
# A fixed vocabulary, never a passthrough: `[scope] commands` and `act_commands` are both ignored
# for an observer — the observe posture is read-only by construction, not by what the instance
# asked for.
READ_ONLY_COMMANDS = (
    "cat", "cksum", "cmp", "cut", "diff", "du", "echo", "env", "file", "find", "getent", "grep", "head",
    "id", "ls", "md5sum", "nl", "od", "pwd", "readlink", "realpath", "sed", "sha1sum",
    "sha256sum", "sort", "stat", "tail", "test", "tree", "uniq", "wc", "which", "whoami", "xargs",
)
# `sed` is here for read-only use (`sed -n '1,40p' file`); it is in the list because an observer may
# need it to view a range of a large file, not because it may write. A harness that fences commands
# more tightly than a name is free to do so; this list is the kernel's own statement of what an
# observer may read with.


def observe_commands() -> list[str]:
    """What an observe-stage body may run: the read-only vocabulary, and nothing else.

    `[scope] commands` and `act_commands` are both ignored here — the vocabulary is the filter, not
    a starting point. A department that runs its own read tool names it in its skill and its brief;
    the posture's machine-readable statement of what an observer may run is fixed, so no scope edit
    can widen an observer into a writer, and no reviewer has to diff a department's scope to know
    what its researchers may execute."""
    return list(READ_ONLY_COMMANDS)


def compile_policy(node: dict, work: dict | None, scope: dict | None, plan: dict | None,
                    budget: dict | None, altitude: str | None = None) -> dict:
    """Build the policy document for one run.

    `node` is the claimed stage (grade, stage, lane); `work` its work (workdir);
    `scope` the department's effective reach (`Kernel.scope(slug)`) — its `roots` are writable,
    its `read_roots` (pooled units, U2) are reads only; `plan` the approved plan output body for
    an execute stage (its `writes` are what the approver saw); `budget` the per-run caps
    (`tokens`/`cost`, None = uncapped).
    """
    stage = node["stage"]
    posture = "act" if stage == "execute" else "observe"
    workdir = (work or {}).get("workdir") or None
    roots = [workdir] if workdir else []
    roots += (scope or {}).get("roots", [])
    read_roots = (scope or {}).get("read_roots", []) or []
    commands = (scope or {}).get("commands") or []
    if posture == "act":
        commands += (scope or {}).get("act_commands") or []
        # EVERY RUN MAY INSPECT. A plan's own verify step runs inside the execute run —
        # posture `act` — and an allowlist naming only the department's act tools refuses
        # the read-only probes the approved plan itself declared (measured live on
        # oss-growth, v2.1.2: `commands` carried `gh`+`git` while the plan verified with
        # `find`/`sort`/`xargs`/`sha256sum`/`test`/`diff`/`grep`/`wc`). The baseline is the
        # SAME read-only vocabulary the observe posture carries — one list, so the two
        # postures can never drift on what "may only look" means. Mutating tools stay out:
        # no `rm`/`mv`/`chmod`, no network fetchers, no `python -c`/`sh -c`.
        commands += list(READ_ONLY_COMMANDS)
    else:
        commands = observe_commands()
    writes = list((plan or {}).get("writes") or []) if posture == "act" else []
    return {
        "version": POLICY_VERSION,
        "grade": node.get("grade"),
        "stage": stage,
        "posture": posture,
        "roots": sorted({r for r in roots if r}),
        "read_roots": sorted({r for r in read_roots if r}),
        "writes": writes,
        "commands": sorted(set(commands)),
        "deny": [],
        "altitude": altitude,
        "denied_write_globs": denied_write_globs(altitude) if altitude else [],
        "budget": {"tokens": (budget or {}).get("tokens"), "cost": (budget or {}).get("cost")},
    }


# F9 (2026-12-04 audit, half-landed): the contract already gives a refusal `remediation` and
# `suggested_command` fields; nothing produced them. A refusal the kernel records itself — the
# harness's refusals.jsonl fallback — arrived as {tool, reason, policy_rule} with no teaching,
# the same bare-enum failure `command_ledger.refusal_detail` was built to end. Keyed on the
# rule's section tail first, then reason text; an unknown shape gets honest blanks, because the
# fields are optional and a guessed fix is worse than none.
_REFUSAL_REMEDIATION = {
    "escalate": {
        "remediation": "the tool is outside this run's allow list; continue with the tools "
                       "policy.json grants and name the refused call in result.refusals so "
                       "rework or the steward can widen the seat's grants",
        "suggested_command": "",
    },
}
_SECTION_REMEDIATION = {
    "roots": "the path is outside this run's writable roots; write inside the workdir or a "
             "declared root, or have the plan declare the write",
    "read_roots": "the path is outside this run's readable roots; read only what the brief and "
                  "policy.json name",
    "writes": "the write is outside the plan's declared writes; declare it in the plan or leave "
              "it for rework",
    "commands": "the command is not in this run's allow list; use a granted command or report "
                "the need in result.refusals",
    "budget": "the call would exceed this run's token/cost cap; finish with what is measured "
              "and report the shortfall",
    "deny": "the call matches a deny rule; there is no in-run override — report it as a blocker",
}


def refusal_detail(entry: dict) -> dict:
    """Enrich one recorded refusal with the remediation the contract already names.

    The rule arrives as `policy_rule` (the harness's own spelling, e.g.
    `policy.json:escalate`), `rule`, or `policy` depending on which hand wrote it — all three
    are read. `remediation`/`suggested_command` are filled only when absent or empty: a harness
    that already teaches is never overwritten by a guess.
    """
    out = dict(entry)
    if (out.get("remediation") or "").strip() and (out.get("suggested_command") or "").strip():
        return out
    rule = str(out.get("policy_rule") or out.get("rule") or out.get("policy") or "")
    section = rule.rsplit(":", 1)[-1].strip() if ":" in rule else ""
    detail = _REFUSAL_REMEDIATION.get(section) or _SECTION_REMEDIATION.get(section)
    if detail is None:
        reason = str(out.get("reason") or "").lower()
        if "allow entry" in reason or "standing grant" in reason or "lockdown" in reason:
            detail = _REFUSAL_REMEDIATION["escalate"]
    if detail:
        out.setdefault("remediation", detail["remediation"])
        out.setdefault("suggested_command", detail["suggested_command"])
        if not (out.get("remediation") or "").strip():
            out["remediation"] = detail["remediation"]
        if not (out.get("suggested_command") or "").strip():
            out["suggested_command"] = detail["suggested_command"]
    return out


def write_policy(run_dir: Path, policy: dict) -> Path:
    p = run_dir / "policy.json"
    p.write_text(json.dumps(policy, indent=2))
    try:
        p.chmod(0o640)   # the enforcing harness must read it (CONTRACT §10, H-07)
    except OSError:  # pragma: no cover - mode is advisory outside isolation
        pass
    return p


def per_run_budget(config: dict, dept_slug: str | None, employee_id: str | None) -> dict:
    """H5: resolve the per-run caps from [budget] — org defaults, then the department's
    override, then the employee's. `tokens_per_run` / `cost_per_run` (0 or absent = no cap).

    Kept in the kernel's own units: tokens are model-agnostic, cost is the invoice
    currency. The harness stops the run at the cap and says so in its result; the
    kernel's own run caps (`max_running_per_dept`) are unchanged.
    """
    b = config.get("budget", {})
    cap = {k: b.get(k, 0) for k in ("tokens_per_run", "cost_per_run")}
    if dept_slug:
        own = (b.get("dept") or {}).get(dept_slug) or {}
        cap.update({k: own.get(k, cap[k]) for k in cap})
    if employee_id:
        own = (b.get("employee") or {}).get(employee_id) or {}
        cap.update({k: own.get(k, cap[k]) for k in cap})
    return {
        "tokens": cap["tokens_per_run"] or None,
        "cost": None if cap["cost_per_run"] in (0, 0.0, None) else float(cap["cost_per_run"]),
    }


# ── the hard guardrail wall (Sprint 4, Task 4.2) ─────────────────────────────
#
# ONE source of truth for "which paths may this altitude write". `check_write_access`
# is called three ways: at plan-routing time (`_route_plan_approval` refuses
# `policy_auto` for a plan whose declared writes hit a denied glob), at policy
# compile time (the run's policy.json carries the same globs so a harness that
# enforces them agrees with the kernel), and at `holon policy check-staged`
# (the git pre-commit hook). There is deliberately no second glob list anywhere.
#
# Altitude names arrive in two spellings: `plane_bridge.actor_altitude_for` says
# board/ceo/hod/emp, while the router and the CLI say chair/ceo/hod/employee.
# `_ALTITUDE_CANON` folds them; an unknown altitude fails CLOSED (treated as
# employee) because a typo must never widen reach.

_ALTITUDE_CANON = {
    "employee": "employee", "emp": "employee",
    "hod": "hod", "head": "hod",
    "ceo": "ceo",
    "chair": "chair", "board": "chair",
}

# Denied for EVERY non-chair altitude. Signing material and the compiled policy
# itself are never a run's to touch; the chair/interactive human is never locked
# out (an operator must always be able to repair the instance).
_DENIED_ALL_NON_CHAIR = (
    "**/signing_key*",
    "**/.signing_key*",
    "**/policy.json",
)

# Employee: the governance surface plus every repo's own rule-books. Adding a NEW
# process-local test is allowed — the globs name `test_guard*` and existing-test
# deletion is a `delete`/`weakening` change_kind the wall refuses separately.
_DENIED_EMPLOYEE = _DENIED_ALL_NON_CHAIR + (
    "holon/**",
    "bylaws/**",
    "**/objectives/**",
    "**/adrs/**",
    "**/guards/**",
    "**/checks.toml",
    "**/external_actions.contract.toml",
    "holon.toml",
    "**/REGRESSION.md",
    "**/docs/decisions/**",
    "**/genome.toml",
    "**/.git/hooks/**",
    "**/tests/test_guard*",
)

# HOD: may strengthen the department's own rule-books (adrs/guards/checks.toml/
# processes/) but may never touch the Board's objectives, the Chair's contract
# signatures, kernel code, instance config, or a sibling venture's root. Denying
# `delete`/`weakening` of an existing guard or ADR is enforced in
# `check_write_access` by change_kind, not by glob — the same path is allowed
# for `modify`/`create`.
_DENIED_HOD = _DENIED_ALL_NON_CHAIR + (
    "holon/**",
    "**/objectives/**",
    "**/external_actions.contract.toml",
    "holon.toml",
    "**/docs/decisions/**",
    "**/genome.toml",
    "**/.git/hooks/**",
)

# CEO: the Board's objectives and the Chair's HMAC contract surface stay denied
# even at the top of the org; kernel edits flow through the constitutional-gate
# worktree pipeline (Task 4.3), not a direct write. Sibling venture roots are
# denied by scope, not glob — the caller passes the dept's own root as
# `repo_root` and `check_write_access` refuses `..` escapes.
_DENIED_CEO = (
    "**/objectives/**",
    "**/external_actions.contract.toml",
    "**/signing_key*",
    "**/.signing_key*",
    "**/policy.json",
    "**/genome.toml",
)

_DENIED_GLOBS = {
    "employee": _DENIED_EMPLOYEE,
    "hod": _DENIED_HOD,
    "ceo": _DENIED_CEO,
    "chair": (),
}

# change_kinds that weaken a rule-book rather than strengthen it. For hod these
# are refused on `**/adrs/**`, `**/guards/**`, `**/checks.toml` — the dept head
# may add and tighten, but removing an active guard needs a waiver + CEO/Board
# record (the waiver path is `allow_self_amend` on the constitutional gate for
# kernel files; for dept files the record is the plan's own approval trail).
_WEAKENING_KINDS = {"delete", "remove", "weakening", "weaken"}
_HOD_STRENGTHENABLE = ("**/adrs/**", "**/guards/**", "**/checks.toml", "**/processes/**")


def canon_altitude(altitude: str | None) -> str:
    """Fold the two altitude spellings to one; unknown/None fails closed to employee."""
    return _ALTITUDE_CANON.get(str(altitude or "").strip().lower(), "employee")


def denied_write_globs(altitude: str | None) -> list[str]:
    """The immutable deny list for one altitude, as compiled into policy.json."""
    return list(_DENIED_GLOBS.get(canon_altitude(altitude), _DENIED_EMPLOYEE))


def _norm_rel(rel_path: str) -> str:
    p = str(rel_path).replace("\\", "/").lstrip("/")
    parts = [seg for seg in p.split("/") if seg not in ("", ".")]
    return "/".join(seg for seg in parts if seg != "..") if ".." not in parts else p


def _matches(rel: str, globs) -> str | None:
    for g in globs:
        if fnmatch.fnmatch(rel, g) or fnmatch.fnmatch("/" + rel, g):
            return g
    return None


def check_write_access(altitude: str | None, rel_path: str,
                       repo_root: str | Path | None = None,
                       change_kind: str = "modify") -> tuple[bool, str, str]:
    """May `altitude` write `rel_path` (repo-relative) with `change_kind`?

    Returns `(allowed, rule, reason)`. `rule` is the glob that decided (or
    `"allow"`); `reason` is the human sentence the CLI prints and the incident
    records. The chair — and an unset interactive human — is never denied:
    locking out the operator is a worse failure than any breach this wall stops.
    """
    alt = canon_altitude(altitude)
    if alt == "chair":
        return True, "allow", "chair altitude is never denied"
    rel = _norm_rel(rel_path)
    if not rel:
        return False, "deny:empty", "an empty path is not a writable target"
    # A `..` escape or an absolute path outside repo_root is out of scope for every
    # non-chair altitude: relative writes stay inside the department's own root.
    raw = str(rel_path).replace("\\", "/")
    if ".." in Path(raw).parts or (repo_root is not None and rel_path_is_absolute_outside(raw, repo_root)):
        return False, "deny:escape", f"{rel_path!r} escapes the department root"
    globs = _DENIED_GLOBS[alt]
    hit = _matches(rel, globs)
    if hit is not None:
        return False, f"deny:{hit}", (f"{alt} may not {change_kind} {rel!r} "
                                      f"(denied by guardrail glob {hit!r})")
    if alt == "hod" and change_kind in _WEAKENING_KINDS:
        hit = _matches(rel, _HOD_STRENGTHENABLE)
        if hit is not None:
            return False, f"deny:weaken:{hit}", (
                f"hod may strengthen but not delete/weaken {rel!r} "
                f"(matched {hit!r}); removal needs a waiver + CEO/Board record")
    return True, "allow", ""


def rel_path_is_absolute_outside(path: str, repo_root: str | Path) -> bool:
    """True when `path` is absolute and resolves outside `repo_root`."""
    if not os.path.isabs(path):
        return False
    try:
        root = Path(repo_root).resolve()
        return not Path(path).resolve().is_relative_to(root)
    except (OSError, ValueError):
        return True


# ── snapshot enforcement: REJECT + QUARANTINE + AUTO-REVERT ──────────────────

def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _diff_snapshots(before: dict, after: dict) -> dict[str, str]:
    """path -> 'created'|'modified'|'deleted' between two {path:(mtime,size)} maps."""
    out = {}
    for p, meta in after.items():
        if p not in before:
            out[p] = "created"
        elif before[p] != meta:
            out[p] = "modified"
    for p in before:
        if p not in after:
            out[p] = "deleted"
    return out


def _rel_to_roots(path: str, roots: list[Path]) -> tuple[str | None, int | None]:
    """(repo-relative path, index of the first root containing it). The index is the
    preimage slot: two roots can carry the same rel (`guards/checks.toml` under both a
    temp workdir and a scope root), and only the root the path lives under holds its
    bytes — restoring a sibling root's copy is corruption, not a revert."""
    try:
        p = Path(path)
    except (TypeError, ValueError):
        return None, None
    for i, root in enumerate(roots):
        try:
            return str(p.relative_to(root)), i
        except ValueError:
            continue
    return None, None


def enforce_guardrail_snapshot(run_id: str, altitude: str | None,
                               pre_snapshot: dict, post_snapshot: dict,
                               workdir: str | Path,
                               quarantine_dir: str | Path,
                               *, roots: list | None = None,
                               preimage_dir: str | Path | None = None) -> dict | None:
    """The post-run wall. Returns None when clean; a breach report dict otherwise.

    For every path the run created/modified/deleted under the scanned roots,
    `check_write_access` decides. A denied path is: byte-restored from the
    pre-run preimage (or moved into quarantine when the run created it),
    recorded in a `.patch` manifest + sha256 sidecar under
    `quarantine_dir/<run_id>/`, and reported so the caller can fail the run
    `guardrail_violation` and refuse submit acceptance.

    `preimage_dir` is where the caller stashed copies of every existing
    denied-glob file before the run (see `guardrail_preimage`); without it a
    modified denied file cannot be restored and the breach is still reported —
    fail-closed either way.
    """
    alt = canon_altitude(altitude)
    if alt == "chair":
        return None
    wd = Path(workdir)
    scan_roots = [Path(r) for r in (roots or [wd]) if r]
    changes = _diff_snapshots(pre_snapshot or {}, post_snapshot or {})
    violations = []
    qdir = Path(quarantine_dir) / str(run_id)
    pre_dir = Path(preimage_dir) if preimage_dir else None
    restored, moved = [], []
    for path, kind in sorted(changes.items()):
        rel, root_idx = _rel_to_roots(path, scan_roots)
        if rel is None or rel in ("", "."):
            # The scan ROOT's own timestamp is container metadata: `_snapshot`
            # records it deliberately (the only trace a create+delete pair
            # leaves), and it changes whenever anything inside does. It is not
            # a write — the same exclusion `_writes_between` makes for its
            # roots. Without this every dispatch breached on `deny:empty`.
            continue
        ok, rule, reason = check_write_access(alt, rel, repo_root=wd, change_kind=kind)
        if ok:
            continue
        violations.append({"path": path, "rel": rel, "change": kind,
                           "rule": rule, "reason": reason})
        target = Path(path)
        # AUTO-REVERT: put back the bytes the run found (preimage), or remove a
        # file the run created. A deleted file is restored from preimage.
        preimage = None
        if pre_dir is not None:
            candidates = ([pre_dir / str(root_idx) / rel] if root_idx is not None else []) + \
                         [pre_dir / rel]   # flat layout: single-root callers and pre-fix runs
            for cand in candidates:
                if cand.is_file():
                    preimage = cand
                    break
        try:
            if kind == "created" and target.exists():
                qdir.mkdir(parents=True, exist_ok=True)
                dest = qdir / "created" / rel
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(target), str(dest))
                moved.append(rel)
            elif preimage is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(str(preimage), str(target))
                restored.append(rel)
            elif kind == "deleted" and preimage is None:
                pass  # nothing to restore from — reported, not hidden
            elif target.exists():
                # modified but no preimage: cannot prove original bytes; leave
                # the file and say so — the incident carries the evidence.
                pass
        except OSError:
            pass
    if not violations:
        return None
    qdir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "run_id": run_id, "altitude": alt, "workdir": str(wd),
        "violations": violations, "restored": restored, "quarantined": moved,
    }
    (qdir / "breach.json").write_text(json.dumps(manifest, indent=2))
    patch = qdir / f"{run_id}.patch"
    lines = [f"# guardrail breach run={run_id} altitude={alt}"]
    for v in violations:
        lines.append(f"{v['change']}\t{v['rel']}\t{v['rule']}\t{v['reason']}")
    patch.write_text("\n".join(lines) + "\n")
    manifest["patch_sha256"] = _sha256_file(patch)
    (qdir / "breach.json").write_text(json.dumps(manifest, indent=2))
    return manifest


# ── the guardrail surface, enumerated cheaply (C-13) ──────────────────────
#
# The wall's preimage and snapshots used to walk EVERY file under the workdir —
# `.git` objects, `var/`, `node_modules`, venvs and all — calling the glob
# matcher on each. Measured on a 10k-file venture that is seconds of stat per
# run, twice (pre + post), for a denied surface that is a few dozen files.
#
# Two rules now keep it cheap without losing coverage:
#
#   * A git worktree is enumerated by GIT, not by walking: `git ls-files`
#     already knows every tracked, untracked AND ignored file in one pass, so
#     the only paths the wall must stat are the ones the altitude's globs
#     deny. `.git/hooks/**` is denied for every non-chair altitude but invisible
#     to ls-files, so exactly that subtree is walked on top.
#   * The byte-copying preimage additionally skips the directories that can
#     never hold a governed surface (`.git` beyond hooks, `var`,
#     `node_modules`, caches, venvs) — a breach there is still caught by the
#     snapshot diff and reported; it just is not byte-restored.

_GIT_TIMEOUT_S = 15.0
# Dir NAMES pruned from the preimage's fallback walk, at any depth — the same
# set a walk would never find a governed file in. `.git` survives ONLY as
# `.git/hooks` (added back explicitly by `worktree_files`).
_PREIMAGE_SKIP_DIRS = frozenset(
    {".git", "var", "node_modules", "__pycache__", ".venv", ".pytest_cache",
     ".mypy_cache", ".ruff_cache", ".tox", ".cache"})


def _git_z(root: Path, args: list[str]) -> list[str] | None:
    try:
        out = subprocess.run(["git", "-C", str(root), *args],
                             capture_output=True, timeout=_GIT_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    return [p for p in out.stdout.decode("utf-8", "replace").split("\0") if p]


def worktree_files(root: Path) -> list[str] | None:
    """Every file under `root` as root-relative posix paths, or None if `root`
    is not inside a git worktree (or git cannot answer — the caller then walks).

    `git ls-files -c -o` covers tracked + visible-untracked; `-o -i` adds the
    gitignored ones (a denied `checks.toml` inside `node_modules/` is still a
    breach). `-- .` scopes to `root` when it is a subdirectory of the repo, and
    the output is relative to `root` itself. `.git/hooks` is appended by hand:
    git never lists its own metadata, and `**/.git/hooks/**` is denied for
    every non-chair altitude.
    """
    if _git_z(root, ["rev-parse", "--git-dir"]) is None:
        return None
    seen: set[str] = set()
    for args in (["ls-files", "-c", "-o", "--exclude-standard", "-z", "--", "."],
                 ["ls-files", "-o", "-i", "--exclude-standard", "-z", "--", "."]):
        files = _git_z(root, args)
        if files is None:
            return None
        seen.update(files)
    # `.git/hooks` only exists as a real directory in a normal clone; in a
    # linked worktree `.git` is a file and the hooks live in the common dir —
    # outside this root, where the wall cannot see them anyway.
    hooks = root / ".git" / "hooks"
    if (root / ".git").is_dir() and hooks.is_dir():
        for dirpath, dirnames, filenames in os.walk(hooks, followlinks=False):
            dirnames[:] = [d for d in dirnames
                           if not (Path(dirpath) / d).is_symlink()]
            for name in filenames:
                p = Path(dirpath) / name
                try:
                    rel = p.relative_to(root).as_posix()
                except ValueError:
                    continue
                seen.add(rel)
    return sorted(seen)


def _denied_rel(rel: str, alt: str, root: Path) -> bool:
    """True when `rel` (root-relative) is on `alt`'s denied surface under the
    STRICTEST change kind — `delete` is what a HOD may not do to its own
    rule-books, so a path denied for delete is snapshotted/preimaged even when
    a modify would have been allowed."""
    try:
        ok, _, _ = check_write_access(alt, rel, repo_root=root, change_kind="delete")
    except Exception:
        return True   # an unanswerable path is treated as denied: fail closed
    return not ok


def _preimage_skipped(rel: str) -> bool:
    """The walk-prune rule applied to a root-relative path: any DIRECTORY part
    named in `_PREIMAGE_SKIP_DIRS` removes it — except a `.git/hooks` subtree,
    the one `.git` path that is a governed surface (`**/.git/hooks/**`)."""
    parts = rel.split("/")
    for i, part in enumerate(parts[:-1]):
        if part == ".git" and i + 1 < len(parts) - 1 and parts[i + 1] == "hooks":
            return False
    return any(part in _PREIMAGE_SKIP_DIRS for part in parts[:-1])


def _combined_glob_matcher(globs) -> "callable":
    """One compiled regex over `globs`, equivalent to `_matches` (which tries
    the rel and the '/'+rel spelling) but ~100x cheaper per path — the guardrail
    wall asks it once per file in a 10k-file tree, where `check_write_access`'s
    per-call `Path.resolve()` made the scan the slowest thing in the run.
    Input rels are already normalized root-relative paths from git or the walk,
    so the escape checks `_matches`' callers perform are not needed here."""
    globs = [g for g in globs if g]
    if not globs:
        return lambda rel: False
    rx = re.compile("|".join(f"(?:{fnmatch.translate(g)})" for g in globs))

    def match(rel: str) -> bool:
        return bool(rx.match(rel) or rx.match("/" + rel))
    return match


def surface_matcher(altitude: str | None):
    """The `interesting(rel)` predicate `_snapshot` uses in guardrail mode:
    True for every root-relative path this altitude could be refused under ANY
    change kind — the denied globs, plus a HOD's strengthen-only surfaces,
    which `delete`/`weakening` still denies. Chair matches nothing."""
    alt = canon_altitude(altitude)
    if alt == "chair":
        return lambda rel: False
    globs = list(_DENIED_GLOBS[alt])
    if alt == "hod":
        globs += [g for g in _HOD_STRENGTHENABLE if g not in globs]
    return _combined_glob_matcher(globs)


def denied_files(root: Path, altitude: str | None) -> list[Path]:
    """Existing files under `root` the altitude may not write — the preimage set.

    Git worktrees enumerate through `worktree_files` (one `git ls-files` pass,
    then only denied paths are stat'ed); anything else takes the bounded walk
    with the unconditional directory skips. Either way the answer is the same
    set the post-run wall will diff against.
    """
    alt = canon_altitude(altitude)
    if alt == "chair" or not root.exists():
        return []
    root = Path(root)
    if root.is_file():
        rel = root.name
        return [root] if _denied_rel(rel, alt, root.parent) else []
    rels = worktree_files(root)
    out: list[Path] = []
    match = surface_matcher(alt)
    if rels is not None:
        for rel in rels:
            rel = rel.lstrip("/")
            if _preimage_skipped(rel) or not match(rel):
                continue
            p = root / rel
            try:
                if p.is_file():
                    out.append(p)
            except OSError:
                continue
        return out
    # Non-git fallback: the bounded walk, pruned and cycle-guarded.
    for p in _walk_bounded(root, depth=6):
        try:
            rel = p.relative_to(root).as_posix()
        except ValueError:
            continue
        if _preimage_skipped(rel) or not match(rel):
            continue
        try:
            if p.is_file():
                out.append(p)
        except OSError:
            continue
    return out


def _walk_bounded(root: Path, depth: int):
    """Files/dirs under `root` to `depth`, symlinked dirs not followed (the
    preimage copies BYTES; a link's target is not this repo's file), the
    unconditional skip set pruned, and (st_dev, st_ino) visited so a bind mount
    or hardlinked ancestor cannot walk forever."""
    seen: set[tuple[int, int]] = set()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dp = Path(dirpath)
        try:
            st = dp.stat()
            key = (st.st_dev, st.st_ino)
        except OSError:
            dirnames[:] = []
            continue
        if key in seen:
            dirnames[:] = []
            continue
        seen.add(key)
        rel_depth = len(dp.relative_to(root).parts)
        if rel_depth >= depth:
            dirnames[:] = []
        dirnames[:] = [d for d in dirnames
                       if (d not in _PREIMAGE_SKIP_DIRS or d == ".git")
                       and not (dp / d).is_symlink()]
        if dp.name == ".git":
            # `.git` is pruned everywhere except `hooks`, the governed subtree.
            dirnames[:] = [d for d in dirnames if d == "hooks"]
        for name in filenames:
            yield dp / name
        for name in dirnames:
            yield dp / name


def guardrail_preimage(roots: list, altitude: str | None,
                       dest_dir: str | Path) -> int:
    """Before a run: copy every existing file matching the altitude's denied
    globs into `dest_dir/<rel>` so `enforce_guardrail_snapshot` can restore it
    byte-for-byte. Returns the number of files stashed. The candidate set comes
    from `denied_files` — git enumeration on a worktree, the pruned bounded
    walk otherwise — so the pass costs the denied surface, not the tree."""
    alt = canon_altitude(altitude)
    if alt == "chair":
        return 0
    dest = Path(dest_dir)
    count = 0
    for i, root in enumerate(roots):
        root = Path(root)
        if not root.exists():
            continue
        base = root if root.is_dir() else root.parent
        for p in denied_files(root, alt):
            try:
                rel = p.relative_to(base).as_posix()
            except ValueError:
                continue
            # The slot is per ROOT, not per rel: `guard_roots` is [workdir] + scope roots and
            # two of them can hold the same denied rel. A flat dest/<rel> lets the last root's
            # copy overwrite the first's, and the wall then "restores" the wrong root's bytes.
            out = dest / str(i) / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copy2(str(p), str(out))
                count += 1
            except OSError:
                continue
    return count


# ── OS sandbox wrapper (bubblewrap) ──────────────────────────────────────
# A driver that does not fence its own observe posture (`read_only_enforced
# = false`) still gets an OS-level boundary when the host can provide one:
# the whole filesystem read-only, a private /tmp, and only the run's own
# directories writable. For act stages the workdir stays writable but the
# altitude's denied governance paths are re-bound read-only ON TOP, so a
# harness with no sandbox of its own still cannot touch them — the
# guardrail wall stays the enforcement of record; this is the floor under it.
#
# Honest fallback is the contract: `sandbox_backend()` probes the host once
# and reports exactly what it found, and `wrap_readonly_sandbox` returns the
# command UNWRAPPED when the probe fails — a run is never told it is
# sandboxed when it is not.
#
# It lives here rather than in `isolation.py` because `isolation.reach`
# already imports `drivers` (for the driver-env read), so `drivers ->
# isolation` would close a module cycle the import-direction pack forbids.
# `policy` is the run-policy leaf every execution module may reach.

_SANDBOX_PROBE: dict | None = None


def sandbox_backend() -> dict:
    """Probe once: can this host confine a process with bubblewrap?

    Returns {"backend": "bwrap"|"none", "detail": str, "bwrap": path|None}.
    The probe runs the real thing (`bwrap --ro-bind / / -- true`), because
    "binary present" is not "userns allowed": a kernel with
    `kernel.unprivileged_userns_clone=0` has bwrap on PATH and refuses every
    sandbox, and reporting the binary's existence as capability would be the
    exact silent-pretense failure this module exists to avoid.
    """
    global _SANDBOX_PROBE
    if _SANDBOX_PROBE is not None:
        return dict(_SANDBOX_PROBE)
    exe = shutil.which("bwrap")
    if not exe:
        _SANDBOX_PROBE = {"backend": "none", "detail": "bwrap is not on PATH",
                          "bwrap": None}
        return dict(_SANDBOX_PROBE)
    try:
        p = subprocess.run(
            [exe, "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
             "--tmpfs", "/tmp", "--", "true"],
            capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        _SANDBOX_PROBE = {"backend": "none",
                          "detail": f"bwrap probe could not run: {e}", "bwrap": exe}
        return dict(_SANDBOX_PROBE)
    if p.returncode == 0:
        _SANDBOX_PROBE = {"backend": "bwrap",
                          "detail": f"{exe}: userns sandbox probe ok", "bwrap": exe}
    else:
        err = (p.stderr or "").strip().splitlines()
        _SANDBOX_PROBE = {"backend": "none",
                          "detail": (f"{exe} present but the sandbox probe failed "
                                     f"(rc={p.returncode}): {err[-1] if err else 'no stderr'}"),
                          "bwrap": exe}
    return dict(_SANDBOX_PROBE)


def wrap_readonly_sandbox(argv, workdir, *, readable_paths=None, writable_paths=(),
                          denied_paths=(), status: dict | None = None) -> tuple:
    """Wrap a rendered driver command in bubblewrap; `(cmd, status)`.

    `argv` is the driver's rendered shell command (a string) or an argv list —
    both end up as `sh -c '<cmd>'` inside the sandbox, so the driver's own
    quoting is untouched. `workdir` is the run's cwd: it exists inside the
    sandbox because `/` is bound read-only at the same path.

    Mount plan, in order (later binds stack on earlier ones):
      --ro-bind <each readable>   the world, read-only (default: `/`)
      --dev /dev --proc /proc --tmpfs /tmp   a working device/proc/tmp
      --bind   <each writable>   the run's own directories, read-write
      --ro-bind <each denied>    governance paths re-fenced OVER a writable
                                 parent — an act stage's workdir can stay
                                 writable while `guards/`, `adrs/`,
                                 `objectives/` and friends stay immutable

    Only paths that exist are bound (a bind onto a missing source fails the
    whole sandbox). When the probe says no bwrap, the command returns
    unwrapped and the status says why — callers record it on the run's log.
    """
    import shlex
    st = dict(status or sandbox_backend())
    if st.get("backend") != "bwrap":
        return argv, {**st, "applied": False}
    exe = st.get("bwrap") or shutil.which("bwrap") or "bwrap"
    binds: list[str] = []
    for rp in (readable_paths or ["/"]):
        rp = str(rp)
        if rp:
            binds += ["--ro-bind", rp, rp]
    binds += ["--dev", "/dev", "--proc", "/proc", "--tmpfs", "/tmp"]
    writable, seen = [], set()
    for wp in writable_paths:
        wp = str(wp)
        if wp and wp not in seen and os.path.exists(wp):
            seen.add(wp)
            writable.append(wp)
            binds += ["--bind", wp, wp]
    denied = []
    for dp in denied_paths:
        dp = str(dp)
        if dp and os.path.exists(dp):
            denied.append(dp)
            binds += ["--ro-bind", dp, dp]
    inner = (" ".join(shlex.quote(str(a)) for a in argv)
             if isinstance(argv, (list, tuple)) else str(argv))
    wrapped = " ".join([shlex.quote(exe), *binds, "--die-with-parent",
                        "--", "sh", "-c", shlex.quote(inner)])
    return wrapped, {**st, "applied": True, "writable": writable, "denied": denied}

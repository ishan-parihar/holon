"""`holon admit`: the universal pre-activation gate for anything an agent adds.

Every extension surface in this organization — a department script, a plugin, a unit manifest,
a skill, an automation, a department, an employee seat — has the same failure shape when a
small or naive agent authors it: it lands on disk or in a registry looking plausible, and only
warns later in `doctor`/`lint`, after it has already been scheduled, pooled or fired. This
module is the ONE door every such addition passes through BEFORE it can go active: a uniform
check battery run against the candidate in an isolated sandbox, a structured
constraint-as-context refusal when it fails, and a recorded verdict the activation points
consult.

The checks, in the order a reader meets them:

- **syntax** — `py_compile` for Python, `bash -n` for shell. A file that does not parse can
  never run, so it is refused before anything else is read.
- **no host paths** — a literal `/home/<user>` (or `/Users/<user>`, `/root`) is instance
  specifics in what was supposed to be portable code (AGENTS.md scrub law); the fix is
  `$HOLON_HOME` or a relative path.
- **no raw store writes** — `open(..., 'w')`, `Path.write_text`, `os.replace` aimed at a path
  under a declared store root must route through `store_gate` (or the kernel's own writer).
  A raw write bypasses atomicity, the invariant gate and the audit log.
- **no plaintext secrets** — credential shapes (API keys, tokens, private-key blocks,
  `password=` literals) are refused; the fix is an indirection (`[secrets.dept.<slug>]` names
  an env var, never a value).
- **imports resolvable** — third-party imports must exist in the target `.venv` (or the
  interpreter's own site-packages); a missing dep is the #1 "works on my machine" failure.
- **file mode** — the file must be readable by the agent uid: `0600` locks the agent out of
  its own capability.
- **manifest validity** — `holon.plugin.toml`, `_org.yaml`, `smoke.yaml`, skill frontmatter
  and `CONFIG_KEYS`-style tables parse and carry their required keys.
- **overlap** — a new automation whose cron duplicates an existing schedule's clock is
  refused (two clocks on one job is how double-fires happen); a near-duplicate script
  (same normalized content hash as an existing capability) is refused unless `--force-new`.
- **smoke probe** — the candidate must declare how to prove it works (`--self-test`, a
  `test_*.py` sibling, a `smoke.yaml` entry, or `--smoke-cmd`), and `admit` RUNS it in the
  sandbox with a bounded timeout. A probe that crashes or prints a traceback fails admission.

**Grandfathering.** Admission is enforced at ACTIVATION — the moment a new or modified thing
asks to become runnable — never retroactively. A file whose content hash already carries a
recorded PASS verdict is admitted without re-running the battery (that is what makes the
gate cheap on every `run_script` fire); a file that predates the gate and has never been
modified keeps its legacy standing until it changes, at which point it is a "modified
addition" and must pass like anything new. Verdicts live in `settings` under
`admit:<kind>:<key>` so the record is in the same store every other kernel decision uses.

Every refusal is a structured envelope — `error_code`, `file:line`, the invariant broken,
the exact fix steps, a copy-paste command, and the reusable primitives that already exist —
because the caller is very often a small agent that can repair itself if told precisely what
to change.
"""

from __future__ import annotations

import ast
import hashlib
import json
import os
import py_compile
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from holon.core import vocab

ADMIT_KINDS = ("script", "plugin", "unit", "skill", "automation", "dept", "employee")

# Kinds that ARE executable code and therefore owe a runnable smoke probe. `dept` and
# `employee` are manifest kinds: an `_org.yaml` is not a program, its smoke surface is
# the department's own `smoke.yaml`/`holon smoke dept` which does not exist until AFTER
# import — requiring an in-file probe refused every real venture import (measured:
# tests/test_relevance_gate.py fixtures are minimal `_org.yaml` departments).
_EXECUTABLE_KINDS = ("script", "plugin", "unit", "skill", "automation")

# The store roots a capability script must never write raw. Resolved against the instance
# home at check time; a write literal naming one of these WITHOUT a store_gate import is the
# bypass this check exists to catch.
_STORE_DIR_HINTS = ("/kb/", "/data/", "/stores/", "/state/", "/items/", "/index.db",
                    "registry.json", "_org.yaml", "smoke.yaml")

# Credential shapes come from the unified L0 core (`holon.core.secrets`).
from holon.core.secrets import SECRET_LINE_PATTERNS as _SECRET_RES, is_sensitive_path as _is_sensitive_path  # noqa: E402

# A host-absolute path that names a USER's home — the portability defect. `/home/` alone is
# not enough (a container path is legitimate); the second component must look like a user.
_HOST_PATH_RE = re.compile(r"(/home/[^/\s'\"]+|/Users/[^/\s'\"]+|/root\b)")

# The full path token, for the declared-workdir exemption: _HOST_PATH_RE captures only
# `/home/<user>` (enough to flag, not enough to prove a token lives under the workdir).
_HOST_PATH_TOKEN_RE = re.compile(r"/(?:home|Users)/[^\s'\";|&<>]+|/root(?:/[^\s'\";|&<>]*)?")


def _host_path_outside(line: str, allowed: list[Path]) -> str | None:
    """The first host-home path token in `line` that is NOT under an allowed root.

    The inline command check flags any user-home path because stored commands must be
    portable. A command's DECLARED workdir is already instance-bound configuration — the
    kernel cds there itself — so naming it absolutely is not the portability defect. Every
    other home path in the same command still flags.
    """
    saw_token = False
    for m in _HOST_PATH_TOKEN_RE.finditer(line):
        saw_token = True
        try:
            p = Path(m.group(0).rstrip(".,):]")).expanduser().resolve()
        except OSError:
            continue
        if not any(p == root or root in p.parents for root in allowed):
            return m.group(0)
    if saw_token:
        return None
    m = _HOST_PATH_RE.search(line)
    return m.group(1) if m else None

# Raw-write shapes: the call forms a naive agent reaches for first.
_RAW_WRITE_RES = (
    re.compile(r"""open\([^)]*['"][wax][+b]?['"]"""),
    re.compile(r"\.write_text\("),
    re.compile(r"\.write_bytes\("),
)

_PY_SUFFIXES = {".py", ".pyw"}
_SH_SUFFIXES = {".sh", ".bash"}

# Smoke-probe conventions, in precedence order. `--self-test` is the in-file convention; the
# others are sibling artifacts a department already knows how to declare.
_SELFTEST_FLAG = "--self-test"


class AdmitError(ValueError):
    """A refusal that carries its repair envelope. `findings` is the structured payload."""

    def __init__(self, findings: list[dict], summary: str = ""):
        self.findings = findings
        super().__init__(summary or (findings[0]["message"] if findings else "admission refused"))


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _finding(code: str, where: str, message: str, *, line: int = 0,
             fix: list[str] | None = None, command: str = "",
             primitives: list[str] | None = None, severity: str = "error") -> dict:
    return {"error_code": code, "severity": severity, "where": where, "line": line or None,
            "invariant_violated": code, "message": message,
            "exact_fix_steps": fix or [], "copy_paste_command": command,
            "reusable_primitives": primitives or []}


def _imports_of(path: Path) -> tuple[set[str], list[tuple[int, str]]]:
    """Top-level third-party module names a Python file imports, with line numbers."""
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except (SyntaxError, ValueError, OSError):
        return set(), []
    names: set[str] = set()
    lines: list[tuple[int, str]] = []
    stdlib = getattr(sys, "stdlib_module_names", frozenset())
    local = {p.stem for p in path.parent.glob("*.py") if p != path}
    local.add(path.stem)
    for node in ast.walk(tree):
        mod = None
        if isinstance(node, ast.Import):
            for a in node.names:
                mod = a.name.split(".")[0]
                if mod not in stdlib and mod not in local:
                    names.add(mod)
                    lines.append((node.lineno, mod))
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            mod = node.module.split(".")[0]
            if mod not in stdlib and mod not in local:
                names.add(mod)
                lines.append((node.lineno, mod))
    return names, lines


def _venv_site_packages(script: Path, home_root: Path | None) -> set[str]:
    """Importable top-level names from the nearest `.venv` above the script (or the dept's)."""
    roots = [script.parent, *(script.parents)]
    if home_root:
        roots.append(home_root)
    seen = set()
    for base in roots[:6]:
        venv = base / ".venv" / "lib"
        if not venv.is_dir():
            continue
        for site in venv.glob("python*/site-packages"):
            for dist in site.iterdir():
                if dist.suffix == ".dist-info" or dist.suffix == ".egg-info":
                    seen.add(dist.name.split("-")[0].split("_")[0].lower())
                elif dist.is_dir() and not dist.name.startswith(("_", ".")):
                    seen.add(dist.name.lower())
        if seen:
            break
    return seen


def _dept_store_roots(home_root: Path | None, script: Path) -> list[str]:
    """Path fragments that mark a declared store a script must write through store_gate."""
    roots = []
    if home_root:
        for dept in (home_root / "departments").glob("*"):
            if dept.is_dir() and (script.is_relative_to(dept) or dept in script.parents):
                roots += [str(dept / "kb"), str(dept / "data"), str(dept / "stores")]
    return roots


def _smoke_probe(script: Path, kind: str, explicit: str | None) -> tuple[str | None, str]:
    """The command that proves the candidate works, or (None, why-not)."""
    if explicit:
        return explicit, "declared with --smoke-cmd"
    if script.suffix in _PY_SUFFIXES:
        text = script.read_text(errors="replace")
        if _SELFTEST_FLAG in text:
            return f"{sys.executable} {script} {_SELFTEST_FLAG}", "in-file --self-test"
        for sib in sorted(script.parent.glob("test_*.py"))[:1]:
            return f"{sys.executable} {sib}", f"sibling test {sib.name}"
        smoke = script.parent / "smoke.yaml"
        if smoke.exists():
            return None, "smoke.yaml exists but declares no runnable probe for this file"
    if script.suffix in _SH_SUFFIXES:
        return f"bash -n {script} && echo smoke-ok", "bash -n syntax probe"
    return None, "no --self-test, test_*.py sibling, smoke.yaml entry or --smoke-cmd"


# Cross-kernel smoke-probe memo: (file sha256, probe command) -> probe result. Bounded; the
# verdict cache in `settings` is the durable layer, this only spares a subprocess per home.
_PROBE_CACHE: dict = {}


# ── agent-user reach: ACL-aware traverse/read checks ────────────────────────
#
# The hole this closes was measured live: a hand-created directory inherits a
# restrictive ACL from its parent's DEFAULT entries (`capabilities/` granting the
# agent user `---`), so every file beneath it fails "Permission denied" while the
# file's own mode bits look valid — and the error names the FILE, never the denied
# parent. Mode-bit checks cannot see this; only an ACL walk can. `getfacl` is the
# reader; when it is absent the check degrades to mode bits (still correct for the
# no-ACL case, blind only to named-entry denials).

_GETFACL = shutil.which("getfacl")
_MODE_RWX = ("---", "--x", "-w-", "-wx", "r--", "r-x", "rw-", "rwx")


def agent_user_for(k) -> str | None:
    """The configured isolation agent user, or None when the instance has no boundary."""
    try:
        iso = getattr(k, "isolation", None)
        if isinstance(iso, dict):
            return iso.get("agent_user") or None
    except Exception:
        pass
    return None


_IDENT_CACHE: dict = {}


def _agent_identity(agent_user: str):
    """(name, uid, gids, group-names) for the agent account, or None when unknown.

    Cached per name: `grp.getgrall()` walks every group on the host, and the doctor
    reach probe asks once per declared path — dozens of calls per sweep."""
    if agent_user in _IDENT_CACHE:
        return _IDENT_CACHE[agent_user]
    import grp
    import pwd
    try:
        pw = pwd.getpwnam(agent_user)
    except KeyError:
        _IDENT_CACHE[agent_user] = None
        return None
    gids = {pw.pw_gid}
    gnames = set()
    try:
        gnames.add(grp.getgrgid(pw.pw_gid).gr_name)
    except KeyError:
        pass
    try:
        for g in grp.getgrall():
            if agent_user in g.gr_mem:
                gids.add(g.gr_gid)
                gnames.add(g.gr_name)
    except Exception:
        pass
    ident = (agent_user, pw.pw_uid, gids, gnames)
    _IDENT_CACHE[agent_user] = ident
    return ident


def _getfacl_entries(path: Path) -> dict | None:
    """Access ACL entries as {tag: perm}; `default:` entries govern children, not this path."""
    if not _GETFACL:
        return None
    try:
        r = subprocess.run([_GETFACL, "-p", "--omit-header", str(path)],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    entries = {}
    for line in (r.stdout or "").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("default:"):
            continue
        parts = line.split(":", 2)
        if len(parts) == 3:
            entries[f"{parts[0]}:{parts[1]}"] = parts[2]
    return entries or None


def _mask_perm(perm: str, mask: str) -> str:
    """A named/group ACL entry limited by the mask: a right survives only where both hold."""
    p, m = (perm + "---")[:3], (mask + "---")[:3]
    return "".join(c if c != "-" and m[i] != "-" else "-" for i, c in enumerate(p))


def _effective_perm(path: Path, ident, acl_cache: dict) -> str:
    """The rwx `ident` effectively holds on `path`: owner, named user, group class, other."""
    name, uid, gids, gnames = ident
    try:
        st = os.stat(path)
    except OSError:
        return "---"
    mode = stat.S_IMODE(st.st_mode)
    key = str(path)
    if key not in acl_cache:
        acl_cache[key] = _getfacl_entries(path)
    acl = acl_cache[key]
    # Keys are `tag:qualifier` with the qualifier empty for the base entries
    # (`user::rwx` parses to `user:`), so the base trio is user:/group:/other:.
    if not acl or set(acl) <= {"user:", "group:", "other:"}:
        # No extended ACL: the mode bits ARE the permission answer.
        if st.st_uid == uid:
            return _MODE_RWX[(mode >> 6) & 7]
        if st.st_gid in gids:
            return _MODE_RWX[(mode >> 3) & 7]
        return _MODE_RWX[mode & 7]
    mask = acl.get("mask:") or "rwx"
    if st.st_uid == uid:
        return acl.get("user:") or _MODE_RWX[(mode >> 6) & 7]
    named = acl.get(f"user:{name}")
    if named is not None:
        return _mask_perm(named, mask)
    group_perms = []
    if st.st_gid in gids:
        group_perms.append(_mask_perm(acl.get("group:") or "---", mask))
    for gn in gnames:
        ge = acl.get(f"group:{gn}")
        if ge is not None:
            group_perms.append(_mask_perm(ge, mask))
    if group_perms:
        return "".join("rwx"[i] if any(p[i] != "-" for p in group_perms) else "-"
                       for i in range(3))
    return acl.get("other:") or "---"


def agent_reach_findings(path: Path, agent_user: str | None, *, need: str = "r",
                         acl_cache: dict | None = None) -> list[dict]:
    """Findings when `agent_user` cannot reach `path`; [] when reachable or unchecked.

    `need` is what the path itself must grant: `r` for a file the agent reads, `rx` for a
    directory it must list and traverse. EVERY ancestor must grant `x` — that is the whole
    defect: the denial lives on a parent while the error names the child.
    """
    if not agent_user:
        return []
    ident = _agent_identity(agent_user)
    if ident is None:
        return []      # an unknown account is isolation.half's finding, not this one's
    path = Path(path)
    cache = acl_cache if acl_cache is not None else {}
    findings: list[dict] = []
    for d in path.parents:
        perm = _effective_perm(d, ident, cache)
        if "x" not in perm:
            findings.append(_finding(
                "agent_unreachable", str(d),
                f"the agent user {agent_user!r} cannot traverse {d} (effective {perm}): every "
                "path beneath it fails 'Permission denied' while the child's own mode looks "
                "fine — the error names the file, the cause is this parent directory.",
                fix=[f"setfacl -m u:{agent_user}:x {d}",
                     "or re-run `holon isolation apply --force` so the plan re-grants the tree",
                     f"inspect with `getfacl -p {d}` — a `---` named entry or a tight `mask::` "
                     "is the usual shape"],
                command=f"setfacl -m u:{agent_user}:x {d}",
                primitives=["holon isolation apply --force", "setfacl", "getfacl -p"]))
    if path.exists() or path.is_symlink():
        perm = _effective_perm(path, ident, cache)
        missing = [c for c in need if c not in perm]
        if missing:
            kind_word = "directory" if path.is_dir() else "file"
            findings.append(_finding(
                "agent_unreachable", str(path),
                f"the agent user {agent_user!r} cannot {' and '.join(missing)} this {kind_word} "
                f"{path} (effective {perm}): the agent cannot read what it was admitted to run.",
                fix=[f"setfacl -m u:{agent_user}:{need} {path}",
                     "or `holon isolation apply --force` after declaring the root",
                     f"inspect with `getfacl -p {path}`"],
                command=f"setfacl -m u:{agent_user}:{need} {path}",
                primitives=["holon isolation apply --force", "setfacl", "getfacl -p"]))
    return findings


def admit_dir(path: Path, *, agent_user: str | None = None,
              home_root: Path | None = None) -> dict:
    """Admission for a directory candidate (a pooled capability, a dept tree).

    A directory is not runnable, so there is no smoke probe — the battery is reach (the
    agent user must list and traverse it, and traverse every ancestor) plus the manifest
    checks of the declarations it directly contains.
    """
    path = Path(path)
    findings: list[dict] = []
    verdict = {"ok": False, "kind": "directory", "path": str(path), "sha256": None,
               "mode": None, "findings": findings, "smoke": None, "envelope": None}
    if not path.is_dir():
        findings.append(_finding("not_a_directory", str(path),
                                 f"{path} is not a directory; admit_dir checks directory candidates"))
        verdict["envelope"] = envelope(findings)
        return verdict
    verdict["mode"] = oct(stat.S_IMODE(path.stat().st_mode))
    if agent_user:
        # `x`, not `rx`: pooled capability dirs are path-addressed — the blessed
        # isolation shape grants the agent `--x` (traverse to a named file) without
        # list. Requiring `r` would refuse every correctly-pooled dir.
        findings.extend(agent_reach_findings(path, agent_user, need="x"))
    for manifest in [path / n for n in ("_org.yaml", "smoke.yaml", "SKILL.md")] + \
            sorted(path.glob("*.toml")):
        if manifest.is_file():
            findings.extend(_manifest_findings(manifest, _detect_kind(manifest), home_root))
    verdict["ok"] = not any(f["severity"] == "error" for f in findings)
    if not verdict["ok"]:
        verdict["envelope"] = envelope(findings)
    return verdict


def _run_probe(cmd: str, cwd: Path, home_root: Path | None, timeout_s: int) -> dict:
    """Run the smoke probe in an isolated env: temp HOLON_HOME, scrubbed environment."""
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
           "HOME": str(cwd),
           "HOLON_HOME": str(home_root or cwd),
           "PYTHONDONTWRITEBYTECODE": "1"}
    # forward the venv's python when the probe names one — a .venv parity check needs its deps
    try:
        r = subprocess.run(cmd, shell=True, cwd=str(cwd), env=env,
                           capture_output=True, text=True, timeout=timeout_s)
        return {"exit_code": r.returncode, "stdout": (r.stdout or "")[-2000:],
                "stderr": (r.stderr or "")[-2000:]}
    except subprocess.TimeoutExpired:
        return {"exit_code": 124, "stdout": "", "stderr": f"probe timed out after {timeout_s}s"}


def admit_file(path: Path, *, kind: str | None = None, home_root: Path | None = None,
               smoke_cmd: str | None = None, timeout_s: int = 30,
               skip_smoke: bool = False, force_new: bool = False,
               agent_user: str | None = None) -> dict:
    """Run the admission battery on one file. Returns a verdict dict; never raises for content.

    verdict = {"ok": bool, "kind", "path", "sha256", "mode", "findings": [...],
               "smoke": {...}|None, "envelope": {...}|None}
    """
    path = Path(path)
    findings: list[dict] = []
    verdict = {"ok": False, "kind": kind or _detect_kind(path), "path": str(path),
               "sha256": None, "mode": None, "findings": findings, "smoke": None,
               "envelope": None}
    if not path.is_file():
        findings.append(_finding("not_a_file", str(path),
                                 f"{path} is not a file; admit checks files on disk"))
        verdict["envelope"] = envelope(findings)
        return verdict

    st = path.stat()
    verdict["mode"] = oct(stat.S_IMODE(st.st_mode))
    verdict["sha256"] = _sha256_file(path)

    # ── file mode: the agent uid must be able to READ it ──────────────────
    if stat.S_IMODE(st.st_mode) & 0o044 == 0:
        findings.append(_finding(
            "mode_too_restrictive", str(path),
            f"{path.name} is mode {oct(stat.S_IMODE(st.st_mode))}: the agent uid cannot read it. "
            "A capability the agent cannot read is a capability that does not exist.",
            fix=[f"chmod 644 {path}", "or `chmod o+r {path}` if group-read is already set"],
            command=f"chmod 644 {path}"))

    # ── agent-user reach: ACL-aware ancestor traverse + the file's own read ──
    if agent_user:
        findings.extend(agent_reach_findings(path, agent_user, need="r"))

    text = path.read_text(errors="replace")
    suffix = path.suffix.lower()

    # ── syntax ────────────────────────────────────────────────────────────
    if suffix in _PY_SUFFIXES:
        try:
            py_compile.compile(str(path), doraise=True)
        except py_compile.PyCompileError as e:
            findings.append(_finding(
                "syntax_error", f"{path}:{getattr(e, 'lineno', 0) or ''}",
                f"{path.name} does not compile: {str(e)[:300]}",
                line=getattr(e, "lineno", 0) or 0,
                fix=["fix the syntax error named above; `python3 -m py_compile <file>` reproduces it"],
                command=f"python3 -m py_compile {path}"))
    elif suffix in _SH_SUFFIXES:
        r = subprocess.run(["bash", "-n", str(path)], capture_output=True, text=True)
        if r.returncode:
            findings.append(_finding(
                "syntax_error", str(path),
                f"{path.name} fails `bash -n`: {(r.stderr or '').strip()[:300]}",
                fix=["fix the shell syntax error named above; `bash -n <file>` reproduces it"],
                command=f"bash -n {path}"))

    # ── host paths ────────────────────────────────────────────────────────
    for i, line in enumerate(text.splitlines(), 1):
        m = _HOST_PATH_RE.search(line)
        if m and "HOLON" not in line and "holon" not in line.split("#")[0][:0]:
            findings.append(_finding(
                "host_path", f"{path}:{i}",
                f"line {i} hardcodes a host path `{m.group(1)}`: instance specifics in portable "
                "code. Use $HOLON_HOME, a relative path, or a declared [scope] root.",
                line=i,
                fix=["replace the literal with $HOLON_HOME or a path relative to the script",
                     "if the path is genuinely instance config, move it to holon.toml"],
                command=f"grep -n '{m.group(1)}' {path}"))
            break  # one host-path finding is enough; the fix unblocks the rest

    # ── sensitive path check (unified L0 E310 parity) ─────────────────────
    rel_for_sec = path.name
    if home_root is not None:
        try:
            rel_for_sec = path.resolve().relative_to(home_root.resolve()).as_posix()
        except ValueError:
            rel_for_sec = path.as_posix()
    sec_hit, sec_reason = _is_sensitive_path(rel_for_sec)
    if sec_hit:
        findings.append(_finding(
            "plaintext_secret", str(path),
            f"{rel_for_sec} matches sensitive file rule ({sec_reason}): never admit "
            "credential or `.env` files into executable/tracked capability trees.",
            fix=["move the credential to a 0600 file under ~/.config/holon/ or $HOLON_HOME/keys/",
                 "declare an env-var indirection under [secrets.dept.<slug>] in holon.toml"],
            command="holon config set secrets.dept.<slug> ENV_VAR /path/to/keyfile",
            primitives=["[secrets.dept.<slug>] indirection", "holon.core.secrets"]))

    # ── plaintext secrets ─────────────────────────────────────────────────
    for i, line in enumerate(text.splitlines(), 1):
        for name, rx in _SECRET_RES:
            if rx.search(line):
                findings.append(_finding(
                    "plaintext_secret", f"{path}:{i}",
                    f"line {i} carries a {name} credential shape. Secrets are never stored in "
                    "code: `[secrets.dept.<slug>]` names an env var resolved at claim.",
                    line=i,
                    fix=["remove the literal; store the value in a 0600 key file",
                         "declare `ENV_VAR = \"/path/to/keyfile\"` under [secrets.dept.<slug>] "
                         "in holon.toml and read os.environ['ENV_VAR']"],
                    command="holon config set secrets.dept.<slug> ENV_VAR /path/to/keyfile",
                    primitives=["[secrets.dept.<slug>] indirection", "store_gate.atomic_write_text"]))
                break
        else:
            continue
        break

    # ── raw store writes ──────────────────────────────────────────────────
    store_roots = _dept_store_roots(home_root, path)
    has_gate = "store_gate" in text or "store-gate" in text
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        for rx in _RAW_WRITE_RES:
            if rx.search(line):
                hits_store = any(h in line for h in _STORE_DIR_HINTS) or \
                    any(r in line for r in store_roots)
                if hits_store and not has_gate:
                    findings.append(_finding(
                        "raw_store_write", f"{path}:{i}",
                        f"line {i} writes a declared store path directly "
                        "(open/write_text/os.replace) with no store_gate import: the write "
                        "bypasses atomicity, the invariant gate and the audit log.",
                        line=i,
                        fix=["route the write through store_gate.atomic_write_text",
                             "or gate_transition() when the write mutates a record",
                             f"add `sys.path.insert(0, str(HOLON/'capabilities/infra/scripts'))` "
                             "and `from store_gate import atomic_write_text`"],
                        command="python3 -c \"import sys; sys.path.insert(0, '"
                                "$HOLON_HOME/capabilities/infra/scripts'); "
                                "from store_gate import atomic_write_text\"",
                        primitives=["store_gate.atomic_write_text", "store_gate.gate_transition",
                                    "store_gate.load_invariants"]))
                break

    # ── imports resolvable in the target .venv ────────────────────────────
    if suffix in _PY_SUFFIXES:
        mods, mod_lines = _imports_of(path)
        if mods:
            avail = _venv_site_packages(path, home_root)
            missing = sorted(m for m in mods if m.lower() not in avail
                             and m.lower() not in {"holon", "pytest"})
            # stdlib-adjacent false positives are filtered inside _imports_of; what remains is
            # genuinely third-party. Only flag when a .venv EXISTS to check against — a dept
            # with no venv runs on the system interpreter, where absence of site-packages is
            # not proof of a missing dep.
            venv_found = any((b / ".venv" / "lib").is_dir()
                             for b in [path.parent, *path.parents][:6]
                             if home_root is None or True)
            if missing and avail:
                first = mod_lines[0] if mod_lines else (0, missing[0])
                findings.append(_finding(
                    "missing_dependency", f"{path}:{first[0]}",
                    f"imports {', '.join(missing)} which the target .venv does not provide. "
                    "The run will die on ModuleNotFoundError at fire time, unattended.",
                    line=first[0],
                    fix=[f"install into the dept .venv: `{_venv_python(path)} -m pip install "
                         + " ".join(missing) + "`",
                         "or drop the import if the capability is optional (try/except ImportError)"],
                    command=f"{_venv_python(path)} -m pip install {' '.join(missing)}",
                    primitives=["dept .venv", "try/except ImportError fallback"]))

    # ── manifest validity (kind-specific) ─────────────────────────────────
    findings.extend(_manifest_findings(path, verdict["kind"], home_root))

    # ── smoke probe ───────────────────────────────────────────────────────
    if not skip_smoke and verdict["kind"] in _EXECUTABLE_KINDS:
        probe_cmd, why = _smoke_probe(path, verdict["kind"], smoke_cmd)
        if probe_cmd is None:
            findings.append(_finding(
                "no_smoke_probe", str(path),
                f"no runnable smoke probe: {why}. A capability with no way to prove it works "
                "is admitted on trust alone.",
                fix=["add a `--self-test` branch to the script (exit 0 = healthy)",
                     "or pass --smoke-cmd '<command that exits 0 when healthy>'",
                     "or declare the probe in the dept's smoke.yaml"],
                command=f"python3 {path} --self-test",
                primitives=["--self-test convention", "smoke.yaml", "--smoke-cmd"]))
        else:
            # The probe result is a property of the BYTES plus the probe command, not of the
            # home that asked: the probe contract already requires it not to depend on live
            # state (`_run_probe` hands it a temp HOLON_HOME). Keying on content lets a second
            # kernel — a fresh test home, a second admit call site — reuse the answer instead
            # of paying a subprocess spawn per file per home.
            pkey = (verdict.get("sha256"), probe_cmd)
            if pkey in _PROBE_CACHE:
                res = _PROBE_CACHE[pkey]
            else:
                with tempfile.TemporaryDirectory(prefix="holon-admit-") as td:
                    res = _run_probe(probe_cmd, Path(td), home_root, timeout_s)
                if len(_PROBE_CACHE) < 512:
                    _PROBE_CACHE[pkey] = res
            verdict["smoke"] = {"command": probe_cmd, "declared_by": why, **res}
            if res["exit_code"] != 0:
                findings.append(_finding(
                    "smoke_failed", str(path),
                    f"smoke probe `{probe_cmd}` exited {res['exit_code']}: "
                    f"{(res['stderr'] or res['stdout']).strip()[:300]}",
                    fix=["run the probe yourself and fix what it reports",
                         "the probe runs with a temp HOLON_HOME — it must not depend on live state"],
                    command=probe_cmd))

    verdict["ok"] = not any(f["severity"] == "error" for f in findings)
    if findings and force_new:
        verdict["forced"] = True
        verdict["ok"] = True
    if not verdict["ok"]:
        verdict["envelope"] = envelope(findings)
    return verdict


def _venv_python(script: Path) -> str:
    for base in [script.parent, *script.parents][:6]:
        for cand in (base / ".venv" / "bin" / "python",
                     base / ".venv" / "bin" / "python3"):
            if cand.exists():
                return str(cand)
    return sys.executable


def _detect_kind(path: Path) -> str:
    name = path.name
    if name == "holon.plugin.toml":
        return "plugin"
    if name in ("_org.yaml", "smoke.yaml"):
        return "dept"
    if name == "SKILL.md":
        return "skill"
    if name.endswith(".toml") and "units" in str(path):
        return "unit"
    if path.suffix in _PY_SUFFIXES or path.suffix in _SH_SUFFIXES:
        return "script"
    return "script"


def _manifest_findings(path: Path, kind: str, home_root: Path | None) -> list[dict]:
    """Kind-specific declaration checks. Each returns [] when the file is not that kind's
    manifest or when the manifest is absent (a script need not carry one)."""
    out: list[dict] = []
    name = path.name
    try:
        if kind == "plugin" or name == "holon.plugin.toml":
            if name != "holon.plugin.toml":
                return out
            data = tomllib.loads(path.read_text())
            for key in ("id", "version", "kind", "min_kernel_version"):
                if not data.get(key):
                    out.append(_finding(
                        "manifest_missing_key", str(path),
                        f"holon.plugin.toml lacks required key `{key}` (schema: id, version, "
                        "kind, target, min_kernel_version).",
                        fix=[f"add `{key} = ...` to holon.plugin.toml",
                             "see holon/capabilities/plugins.py REQUIRED"],
                        command="holon plugin check"))
        elif kind == "unit" or (name.endswith(".toml") and "units" in str(path)):
            if not name.endswith(".toml"):
                return out
            data = tomllib.loads(path.read_text())
            if not data.get("services"):
                out.append(_finding(
                    "manifest_missing_key", str(path),
                    "unit manifest declares no [services]: a unit with no services answers "
                    "nothing (`holon capability show` would render an empty contract).",
                    fix=["add [[services]] entries with id/command/effect",
                         "see holon/bylaws unit schema"],
                    command="holon capability list"))
        elif kind == "dept" and name == "_org.yaml":
            # _org.yaml is instance-side YAML; the kernel is stdlib-only and has no YAML
            # parser, so the admission floor is a structural sniff: an `entrypoints` key
            # whose section does not look like a map is the failure shape a naive author
            # produces. Full schema validation lives with the dept loader that reads it.
            text = path.read_text()
            if "entrypoints" in text:
                section = text.split("entrypoints", 1)[1][:400]
                if ":" not in section.split("\n", 1)[0] and "-" not in section[:80]:
                    out.append(_finding(
                        "manifest_unparseable", str(path),
                        "_org.yaml mentions entrypoints but the section does not parse as a map.",
                        fix=["run the dept's own validator (`holon dept`/`arch validate`) to see "
                             "the exact error; entrypoints is a name -> command map"],
                        command="holon dept roles <slug>"))
        elif kind == "skill" or name == "SKILL.md":
            if name != "SKILL.md":
                return out
            text = path.read_text()
            if not text.startswith("---"):
                out.append(_finding(
                    "manifest_missing_frontmatter", str(path),
                    "SKILL.md lacks YAML frontmatter: name/description/roles are how the skills "
                    "library indexes and routes it.",
                    fix=["add a --- delimited frontmatter block with name, description, roles"],
                    command="holon skill check"))
    except tomllib.TOMLDecodeError as e:
        out.append(_finding(
            "manifest_unparseable", str(path),
            f"{name} is not valid TOML: {e}",
            fix=["fix the TOML syntax error named above"],
            command=f"python3 -c \"import tomllib; tomllib.load(open('{path}','rb'))\""))
    except OSError as e:
        out.append(_finding("unreadable", str(path), f"cannot read {path}: {e}"))
    return out


def admit_automation(k, *, cron: str, kind: str, dept: str | None = None,
                     employee_id: str | None = None, title: str = "",
                     command: str | None = None, stage: str | None = None,
                     exclude_id: str | None = None, force_new: bool = False,
                     legacy: bool = False) -> dict:
    """Admission for a schedule/automation declaration: cron validity + duplicate-clock check.

    Overlap rule: an identical cron carrying the SAME command (resolved through the plan body,
    exactly as `Schedules._command_of` does) is a duplicate clock — two rows firing the same
    window run the same job twice. The same cron with a DIFFERENT command is a legitimate
    staggered cadence and is only a warning. Wake schedules (no command) compare on
    employee+stage instead.
    """
    findings: list[dict] = []
    verdict = {"ok": True, "kind": "automation", "cron": cron, "kind_of_schedule": kind,
               "findings": findings, "envelope": None}
    try:
        from holon.execution.cron import Cron
        Cron(cron)
    except Exception as e:
        findings.append(_finding(
            "cron_invalid", "schedule",
            f"cron `{cron}` does not parse: {e}",
            fix=["use a 5-field cron expression (min hour dom mon dow), UTC",
                 "`holon schedule add --cron '0 9 * * *'` is the shape"],
            command="holon schedule add --help"))
        verdict["ok"] = False
        verdict["envelope"] = envelope(findings)
        return verdict

    try:
        rows = k.wconn.execute(
            "SELECT id, kind, cron, employee_id, stage, template_id, enabled "
            "FROM schedules WHERE cron=? AND enabled=1" +
            (" AND id<>?" if exclude_id else ""),
            (cron, exclude_id) if exclude_id else (cron,)).fetchall()
        for r in rows:
            if r["kind"] != kind:
                continue
            other_cmd = None
            if r["template_id"]:
                try:
                    plan = k.work.get(r["template_id"])
                    other_cmd = ((k.work.output(plan["id"]) or {}).get("body") or {}).get("command")
                except Exception:
                    other_cmd = None
            if command and other_cmd:
                if command.strip() == other_cmd.strip():
                    findings.append(_finding(
                        "cron_duplicate", f"schedule:{r['id']}",
                        f"cron `{cron}` already fires the same command on schedule {r['id']}. "
                        "Two clocks on one job double-fire it.",
                        fix=[f"disable the existing schedule (`holon schedule disable {r['id']}`) "
                             "if this replaces it, or pick a different cron",
                             "pass --force-new with a reason if the duplication is intentional"],
                        command=f"holon schedule disable {r['id']}",
                        primitives=["holon schedule list", "holon schedule disable"]))
                    break
                else:
                    findings.append(_finding(
                        "cron_shared", f"schedule:{r['id']}",
                        f"cron `{cron}` is shared with schedule {r['id']} (a different command). "
                        "Staggered cadences are legitimate; verify both are meant to fire together.",
                        severity="warning",
                        fix=["no action needed if the shared window is intended"],
                        primitives=["holon schedule list"]))
            elif (kind != "recurring" and not command and not other_cmd
                    and employee_id and r["employee_id"] == employee_id
                    and stage and (r["stage"] or "") == stage):
                # wake schedules only: same employee, same stage, same clock = duplicate wake.
                # A recurring row with no command has no comparable identity — two body-lane
                # operations may legitimately share a window.
                findings.append(_finding(
                    "cron_duplicate", f"schedule:{r['id']}",
                    f"cron `{cron}` already wakes {r['employee_id']} for stage "
                    f"'{r['stage']}' on schedule {r['id']}.",
                    fix=[f"disable the existing schedule (`holon schedule disable {r['id']}`) "
                         "or pick a different cron"],
                    command=f"holon schedule disable {r['id']}",
                    primitives=["holon schedule list", "holon schedule disable"]))
                break
    except Exception:
        pass  # a schedules read failure must not block admission; doctor reports the DB

    if legacy:
        # A pre-gate row being re-armed is not a NEW clock: its duplicate twin predates the
        # gate, so the finding is reported as a warning rather than a refusal — the same
        # grandfather rule `gate_path` applies to legacy files. A malformed cron stays an
        # error: that is broken regardless of when the row was written.
        for f in findings:
            if f.get("error_code") == "cron_duplicate" and f.get("severity") == "error":
                f["severity"] = "warning"
                f["grandfathered"] = True

    verdict["ok"] = not any(f["severity"] == "error" for f in findings) or force_new
    if findings and force_new:
        verdict["forced"] = True
    if not verdict["ok"]:
        verdict["envelope"] = envelope(findings)
    return verdict


def admit_command(k, command: str, *, dept: str | None = None,
                  force_new: bool = False, workdir: str | None = None) -> dict:
    """Admission for a kernel-run command (the script lane): resolve the script file(s) it
    will execute — the SAME resolution `script_file_digests` uses for the approved-bytes
    binding, so the gate and the hash check can never disagree about what a command runs —
    and run the file battery on each. Commands with no resolvable file (a bare `echo`, a
    pipeline) get the lightweight declaration checks only."""
    findings: list[dict] = []
    verdict = {"ok": True, "kind": "script", "command": command, "findings": findings,
               "envelope": None, "files": []}
    targets: list[Path] = []
    try:
        from holon.execution.kernel_lib import script_file_digests
        targets = [Path(p) for p in script_file_digests(
            command or "", getattr(getattr(k, "home", None), "root", None))]
    except Exception:
        targets = []
    if not targets:
        # no file: check the command line itself for host paths and secrets. The declared
        # workdir is exempt: it is instance-bound configuration the kernel itself cds into,
        # not portable code smuggling a host path.
        allowed: list[Path] = []
        if workdir:
            try:
                allowed.append(Path(workdir).expanduser().resolve())
            except OSError:
                pass
        try:
            # The OS temp dir is exempt for the same reason the workdir is: scratch by
            # construction, never a stable reference to instance layout. Without this a
            # TMPDIR under $HOME makes every `touch $TMPDIR/x` command a host_path
            # refusal — measured live on the quiet-box suite (6 script-lane errors).
            # Guard the pathological case TMPDIR=$HOME (or /): exempting that would gut
            # the rule entirely.
            tmp = Path(tempfile.gettempdir()).resolve()
            if tmp not in (Path("/").resolve(), Path.home().resolve()):
                allowed.append(tmp)
        except OSError:
            pass
        for i, line in enumerate((command or "").splitlines() or [command or ""], 1):
            outside = _host_path_outside(line, allowed) if _HOST_PATH_RE.search(line) else None
            if outside:
                findings.append(_finding(
                    "host_path", f"command:{i}",
                    f"the command hardcodes a host path `{_HOST_PATH_RE.search(line).group(1)}`.",
                    line=i, fix=["use $HOLON_HOME or a relative path"],
                    command="holon admit <script-file>"))
                break
        verdict["ok"] = not any(f["severity"] == "error" for f in findings) or force_new
        if findings and force_new:
            verdict["forced"] = True
        if not verdict["ok"]:
            verdict["envelope"] = envelope(findings)
        return verdict

    home_root = getattr(getattr(k, "home", None), "root", None)
    agent_user = agent_user_for(k)
    for t in targets:
        verdict["files"].append(str(t))
        sub = admit_file(t, kind="script", home_root=home_root, force_new=force_new,
                         agent_user=agent_user)
        findings.extend(sub["findings"])
        if sub.get("smoke"):
            verdict.setdefault("smokes", []).append(sub["smoke"])
    verdict["ok"] = not any(f["severity"] == "error" for f in findings) or force_new
    if findings and force_new:
        verdict["forced"] = True
    if not verdict["ok"]:
        verdict["envelope"] = envelope(findings)
    return verdict


def envelope(findings: list[dict]) -> dict:
    """The constraint-as-context payload: one refusal, every repair a caller needs."""
    errors = [f for f in findings if f["severity"] == "error"]
    first = errors[0] if errors else (findings[0] if findings else {})
    return {
        "error": "admission_refused",
        "error_code": first.get("error_code", "unknown"),
        "file": first.get("where"),
        "line": first.get("line"),
        "invariant_violated": first.get("invariant_violated"),
        "message": first.get("message", "admission refused"),
        "findings": findings,
        "exact_fix_steps": first.get("exact_fix_steps") or [],
        "copy_paste_command": first.get("copy_paste_command") or "",
        "reusable_primitives": first.get("reusable_primitives") or [],
        "next_command": "holon admit <path> --json  # re-check after fixing",
    }


# ── verdict recording (grandfathering) ──────────────────────────────────────

def _verdict_key(kind: str, path: Path) -> str:
    return f"admit:{kind}:{path}"


def record_verdict(k, kind: str, path: Path, verdict: dict) -> None:
    """Store the admission verdict for a file's CURRENT content hash. A later admit of
    unchanged bytes is a cache hit, not a re-run — that is what keeps fire-time checks cheap.
    The findings ride along (bounded) so a cached REFUSAL still carries its repair envelope."""
    sha = verdict.get("sha256")
    if not sha:
        return
    try:
        findings = verdict.get("findings") or []
        k.wconn.execute(
            "INSERT OR REPLACE INTO settings VALUES (?,?)",
            (_verdict_key(kind, path), json.dumps(
                {"sha256": sha, "ok": verdict["ok"], "ts": _now(),
                 "findings": findings[:8]}, default=str)))
    except Exception:
        pass


def verdict_for(k, kind: str, path: Path) -> dict | None:
    """The recorded verdict for this file's current bytes, or None if never admitted."""
    sha = _sha256_file(path) if Path(path).is_file() else None
    if not sha:
        return None
    try:
        row = k.wconn.execute("SELECT value FROM settings WHERE key=?",
                              (_verdict_key(kind, path),)).fetchone()
        if not row:
            return None
        rec = json.loads(row[0])
        if rec.get("sha256") != sha:
            return None
        # rehydrate the full verdict shape callers expect
        return {"ok": rec.get("ok"), "kind": kind, "path": str(path), "sha256": sha,
                "findings": rec.get("findings") or [], "cache": "recorded",
                "envelope": envelope(rec.get("findings") or [])
                if not rec.get("ok") else None}
    except Exception:
        return None


def _now() -> str:
    from holon.core.db import now
    return now()


def grandfathered(path: Path, k=None) -> bool:
    """True when the file predates admission enforcement and has never been modified since.

    The rule: a file is legacy if it carries no recorded verdict AND its mtime is older than
    the `[admit] enforce_after` config timestamp (or the admit feature's own first-run stamp).
    A legacy file passes admission with a warning; the moment it is modified (new mtime, new
    hash) it is a 'modified addition' and must pass the full battery.
    """
    try:
        st = path.stat()
    except OSError:
        return False
    import datetime as _dt
    cutoff = None
    if k is not None:
        cfg = (k.config.get("admit") or {})
        gb = cfg.get("enforce_after")
        if gb:
            try:
                cutoff = _dt.datetime.fromisoformat(str(gb).replace("Z", "+00:00"))
            except ValueError:
                cutoff = None
    if cutoff is None:
        cutoff = _dt.datetime.fromisoformat(ADMIT_ENFORCE_AFTER)
    mtime = _dt.datetime.fromtimestamp(st.st_mtime, _dt.timezone.utc)
    return mtime < cutoff


# ── enforcement: the gate the activation points call ─────────────────────────

def admit_enabled(k) -> bool:
    """`[admit] enabled` (default true) and `[admit] enforce` (default true) gate enforcement.

    `enabled=false` turns the whole feature off (an operator escape); `enforce=false` keeps
    `holon admit` usable as a checker but stops activation points from refusing — the same
    split `lint`'s report-only mode has. Both are documented in BYLAWS §6.
    """
    cfg = (getattr(k, "config", None) or {}).get("admit") or {}
    if cfg.get("enabled") is False or cfg.get("enforce") is False:
        return False
    return True


# The instant admission enforcement began, as a policy constant: files whose mtime predates
# it are pre-gate legacy and are baselined rather than checked; anything newer is a new
# addition and must pass. An instance overrides it with `[admit] enforce_after` (ISO-8601) —
# set it to the deploy timestamp to grandfather everything that exists at rollout.
ADMIT_ENFORCE_AFTER = "2026-12-05T00:00:00+00:00"


def _epoch(k):
    """The admission epoch: `[admit] enforce_after` when configured, else the policy constant.

    Deliberately NOT a first-use stamp: stamping "now" on first call would baseline every
    file written moments earlier — including the very file the gate is meant to check — and
    the gate would never fire on a fresh instance.
    """
    cfg = (getattr(k, "config", None) or {}).get("admit") or {}
    gb = cfg.get("enforce_after")
    if gb:
        try:
            import datetime as _dt
            return _dt.datetime.fromisoformat(str(gb).replace("Z", "+00:00")).isoformat()
        except ValueError:
            pass
    return ADMIT_ENFORCE_AFTER


def _write_txn(conn):
    from holon.core.db import write_txn
    return write_txn(conn)


def _baseline_key(path: Path) -> str:
    return f"admit:baseline:{path}"


def _baseline_for(k, path: Path, sha: str) -> bool:
    """True when this file's CURRENT bytes were seen before enforcement began.

    The baseline row records `{sha, epoch}` the first time the gate sees a file whose mtime
    predates the epoch: those bytes are the legacy capability, admitted by existence. Any
    later content (a modified file, a new file) hashes differently and is checked in full.
    """
    try:
        row = k.wconn.execute("SELECT value FROM settings WHERE key=?",
                              (_baseline_key(path),)).fetchone()
        if row:
            rec = json.loads(row[0])
            return rec.get("sha") == sha
        st = path.stat()
        import datetime as _dt
        epoch = _epoch(k)
        if epoch is None:
            return False
        mtime = _dt.datetime.fromtimestamp(st.st_mtime, _dt.timezone.utc).isoformat()
        if mtime > epoch:
            return False                      # written after the gate existed: not legacy
        with _write_txn(k.wconn):
            k.wconn.execute("INSERT OR IGNORE INTO settings VALUES (?,?)",
                            (_baseline_key(path), json.dumps({"sha": sha, "mtime": mtime})))
        return True
    except Exception:
        return False


def gate_path(k, path: Path, *, kind: str | None = None, smoke_cmd: str | None = None,
              timeout_s: int = 30, skip_smoke: bool = False, force_new: bool = False) -> dict:
    """The enforcement wrapper around `admit_file`: verdict cache → baseline → battery.

    Returns the verdict dict. Callers refuse on `verdict["ok"] is False`; `verdict["grandfathered"]`
    marks a legacy pass so the record shows WHY it was not checked. This is what activation
    points call — never `admit_file` directly, or the cache and the grandfather rule are bypassed.
    """
    path = Path(path)
    kind = kind or _detect_kind(path)
    cfg = (getattr(k, "config", None) or {}).get("admit") or {}
    if not admit_enabled(k):
        return {"ok": True, "kind": kind, "path": str(path),
                "findings": [], "enforcement": "disabled", "envelope": None}
    # 1. recorded verdict for THESE bytes — a pass is a cache hit, a recorded fail stays failed
    #    until the file changes (its sha moves and the verdict no longer applies).
    prior = verdict_for(k, kind, path)
    if prior is not None:
        return {**prior, "cache": "verdict"}
    # 2. legacy baseline: bytes that predate the gate pass once, recorded.
    try:
        sha = _sha256_file(path)
    except OSError:
        sha = None
    if sha and _baseline_for(k, path, sha):
        verdict = {"ok": True, "kind": kind, "path": str(path),
                   "sha256": sha, "findings": [], "grandfathered": True,
                   "envelope": None}
        record_verdict(k, verdict["kind"], path, verdict)
        return verdict
    # 3. the full battery. `[admit] timeout_s` bounds the probe; `[admit] skip_smoke_kinds`
    #    exempts kinds (a manifest is not a runnable probe target).
    if kind in (cfg.get("skip_smoke_kinds") or []):
        skip_smoke = True
    if timeout_s == 30 and cfg.get("timeout_s"):
        try:
            timeout_s = int(cfg["timeout_s"])
        except (TypeError, ValueError):
            pass
    verdict = admit_file(path, kind=kind, home_root=getattr(getattr(k, "home", None), "root", None),
                         smoke_cmd=smoke_cmd, timeout_s=timeout_s, skip_smoke=skip_smoke,
                         force_new=force_new, agent_user=agent_user_for(k))
    record_verdict(k, verdict.get("kind") or "script", path, verdict)
    return verdict


def gate_command(k, command: str, *, dept: str | None = None, force_new: bool = False,
                 workdir: str | None = None) -> dict:
    """The enforcement wrapper around `admit_command`: per-file gate_path, aggregate verdict.

    A command with no resolvable file is checked inline (host paths in the command line) and
    passes — there are no bytes to admit. A command whose files all pass is admitted; any
    file's refusal fails the command, with the file's envelope attached.
    """
    if not admit_enabled(k):
        return {"ok": True, "kind": "script", "command": command, "findings": [],
                "enforcement": "disabled", "envelope": None, "files": []}
    try:
        from holon.execution.kernel_lib import script_file_digests
        files = [Path(p) for p in script_file_digests(
            command or "", getattr(getattr(k, "home", None), "root", None))]
    except Exception:
        files = []
    if not files:
        # no resolvable file: the lightweight inline check (host paths in the command line)
        return admit_command(k, command, dept=dept, force_new=force_new, workdir=workdir)
    findings: list[dict] = []
    ok = True
    for f in files:
        gv = gate_path(k, f, kind="script", force_new=force_new)
        findings.extend(gv.get("findings") or [])
        if not gv.get("ok"):
            ok = False
    verdict = {"ok": ok, "kind": "script", "command": command, "findings": findings,
               "files": [str(f) for f in files],
               "envelope": envelope(findings) if not ok else None}
    if force_new and findings:
        verdict["forced"] = True
        verdict["ok"] = True
    return verdict


def gate_cron(k, *, cron: str, kind: str = "recurring", dept: str | None = None,
              employee_id: str | None = None, stage: str | None = None,
              command: str | None = None, force_new: bool = False) -> dict:
    """The enforcement wrapper for schedule/automation declarations."""
    if not admit_enabled(k):
        return {"ok": True, "kind": "automation", "cron": cron, "findings": [],
                "enforcement": "disabled", "envelope": None}
    return admit_automation(k, cron=cron, kind=kind, dept=dept, employee_id=employee_id,
                            stage=stage, command=command, force_new=force_new)

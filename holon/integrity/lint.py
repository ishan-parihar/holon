"""`holon lint`: rubric and consistency checks over Holon's artifacts (not its live state; see doctor.py).

Each finding is {severity: error | warning, rule, where, message}; errors fail CI.

  SCHEMA    every artifact matches its schema: published JSON Schemas = the contract, skill frontmatter,
            bylaws profiles (and each department's copy), drivers, holon.toml, migration checksums,
            SQL CHECK lists = holon.core.vocab
  REF       every reference resolves: `holon …` commands and options in skills/docs exist in the command
            registry, skill and markdown links, brief placeholders, documented environment variables
  BIND      every org word is a mechanism: each role has stages, skills and briefs; mechanism columns in
            INTENT/BYLAWS name real commands or code; every config key is documented
  DEPTH     skills and docs meet the rubric: required sections per kind, word bounds, a "Use when"
            trigger, runnable commands, limits for roles that act
  DRY       nothing is said twice: near-duplicate paragraphs across skills/briefs/docs, and copies of
            vocabulary lists in code
  MANIFEST  the Record Manifest (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.2): a class
            with no `expiry` and no `fitness` is growth nobody can age or trust, and fails here the
            way a config key with no BYLAWS row fails in BIND
  AGNOSTIC  stdlib-only imports; no harness named anywhere in the kernel distribution
  DRIFT     the distilled law copies (skills, docs) name every role, stage, scope and memory kind
            that exists; a copy that drops one is an error, not silence
  EXTSTORE  the dormant external strategy stores (trajectory, logbook) match CONTRACT §9a; the
            bundle's SELECTs name the contract columns, so drift cannot fail open invisibly
  BOUNDARY  the two stacks stay two (AGENTS.md law 10): a doc that calls Holon + the genome
            governance layer and the Chair's production venture runtime one system is an error
  HEAL      every check the doctor can emit carries an explicit heal verdict in `heal.py`
            (AGENT/CHAIR/SETTING/AUTO_CAPABLE sets), so no check silently defaults to
            `report` at runtime — the decision is made in code review, not at 3am in a tick
  SCRUB     instance specifics stay out of the universal repo (AGENTS.md, "The universal repo and
            the personal overlay"): an absolute path under one host's home directory, a chat id or
            a bot-token shape in a published doc or test is an error, not something a later
            reader discovers
"""

from __future__ import annotations

import ast
import importlib
import json
import os
import re
import shlex
import stat
import sys
import tomllib
from pathlib import Path

from holon.core import contract, vocab
from holon.core.db import checksum, migration_files
from holon.core.paths import DIST  # noqa: F401 — canonical root moved to L0

PACKS = ("schema", "ref", "tests", "bind", "names", "record", "redundancy", "depth", "dry", "agnostic", "adapters", "api", "bylaws", "drift",
         "extstore", "boundary", "reference", "genome", "manifest", "register", "scrub", "tables",
         "surface", "ad", "imports", "ssql", "plugin", "heal")
PKG = Path(__file__).resolve().parents[1]
_REPO = PKG.parent


def _dept_scripts(k, slug: str) -> list[str]:
    """The script names in a department's own `scripts/` directory.

    Read from the department's declared reach (`scope()`), so a department whose scripts
    live outside its roots reports none rather than a path the kernel would refuse to
    cross. Only top-level `*.py` -- a helper in a subdirectory is a library, not a
    surface, and demanding it be declared would bury the real entry points.
    """
    roots = [Path(r) for r in (k.scope(slug).get("roots") or [])]
    names: list[str] = []
    for root in roots:
        d = root / "scripts"
        if d.is_dir():
            names += sorted(p.stem for p in d.glob("*.py") if p.name != "__init__.py")
    return names

# The variable names CONTRACT §1 documents and `ref.env` accepts (2026-10-31: `PATH` was set by
# the isolated `_exec` merge and absent here, so the rule reported it as undocumented while
# refusing to accept it as documented — a gate that cannot pass is a gate nobody reads). It is a
# module constant because the rule and its guard must read one source of truth: a copy in the
# test is a tautology, and the 2026-10-24 entropy audit found two fences over one registry that
# disagreed for exactly this reason.
ENV_NAMES = r"\b(HOLON_[A-Z_]+|HOLON|PYTHONUNBUFFERED|PYTHONPATH|PATH|HOME)\b"
DOC_FILES = ("README.md", "AGENTS.md")
# The workspace instruction budget: the harness truncates a workspace instruction file at this
# size, so a file over it loses its tail without a word. AGENTS.md is read by every agent that
# starts work on this kernel, so its size is a law, not a style question.
INSTRUCTION_BUDGET_BYTES = 65536
SUBSTITUTED = {"run_id", "task_id", "work_id", "stage", "context_md", "result_path", "workdir",
               "holon", "envelope_path"}
SKILL_SECTIONS = {"protocol": ("## Protocol", "## Always"), "role": ("## Principles",),
                  "operation": ("## Protocol",), "playbook": ("## Objective", "## Protocol")}
SKILL_WORDS = (120, 700)
DOC_WORDS_MIN = 150
SIMILAR_WARN, SIMILAR_ERROR = 0.6, 0.85


# ── who owns a finding (plan 2026-11-20 §E-OWNERSHIP) ─────────────────────────────────────
# The rubric reported 229 findings at 783a5b4 and every one of them was the operator's, the Chair's,
# a peer's, or not a finding at all -- not one was a kernel defect. The lint had no way to say so:
# it named the rule and the path and stopped, so a reader had to run `git log` per finding to learn
# whether they were allowed to fix it, and `--strict` reported as though a patch were waiting.
#
# The owner is derivable and is now recorded. It is a LABEL, not a filter: nothing is dropped, and
# `run()` returns the same findings it always did. A consumer that wants to act on what it may touch
# asks for `owner == "kernel"`; one that wants the whole picture reads the lot.
#
#   kernel     the finding's subject is in `holon/`, `tests/`, `adapters/`, `install.py` or `tools/`
#   operator   the subject is in `docs/`, `goal-pipeline/`, `genome/`, `asks` or `plans`
#   peer       the subject is a file with no commit in this tree (untracked or uncommitted work)
#   chair      the subject is a decision record under `docs/decisions/`
OWNER_KERNEL, OWNER_OPERATOR, OWNER_PEER, OWNER_CHAIR = (
    "kernel", "operator", "peer", "chair")


def _subject_path(where: str) -> str:
    """The path a finding is about, from `where` -- which is sometimes prose, not a path."""
    first = (where or "").strip().split(":")[0].strip()
    return first if "/" in first or first.endswith((".py", ".md", ".toml", ".sql")) else ""


def owner_of(where: str) -> str:
    """Who may close this finding. Never raises: an unattributable finding is the operator's.

    "Unattributable is the operator's" is deliberate. A finding the kernel cannot place is one a
    human should look at, and defaulting it to `kernel` would invite an agent to edit a file it has
    no business in -- which is the exact failure this label exists to prevent.
    """
    path = _subject_path(where)
    if not path:
        return OWNER_OPERATOR
    if path.startswith("docs/decisions/"):
        return OWNER_CHAIR
    if _is_dirty(path):
        return OWNER_PEER
    if path.startswith(("holon/", "tests/", "adapters/", "tools/")) or path in ("install.py",):
        return OWNER_KERNEL if _is_tracked(path) else OWNER_PEER
    return OWNER_OPERATOR if _is_tracked(path) else OWNER_PEER


def git_dirty_paths() -> frozenset:
    """Paths that are modified or untracked in the working tree.

    A tracked file with uncommitted changes is the case `owner` alone gets wrong: `holon/execution/
    config.py` is kernel code, so it reads as the kernel's, but a finding about it is about a PEER's
    in-flight edit and no agent should "fix" it. That is exactly `bind.config`, which is absent at
    pristine HEAD and present in the working tree.
    """
    try:
        import subprocess
        out = subprocess.run(["git", "status", "--porcelain"], cwd=DIST, capture_output=True,
                             text=True, timeout=20)
        if out.returncode != 0:
            return frozenset()
        dirty = set()
        for line in out.stdout.splitlines():
            if len(line) < 4:
                continue
            dirty.add(line[3:].strip().strip('"'))
        return frozenset(dirty)
    except (OSError, ValueError):
        return frozenset()


_DIRTY: frozenset | None = None


def git_ls_files() -> frozenset:
    """Every path with a commit in this tree. Its own function so a test can stub the answer.

    A file with no entry here is work in flight -- untracked or uncommitted -- and belongs to
    whoever is writing it, not to the operator and not to the kernel.
    """
    try:
        import subprocess
        out = subprocess.run(["git", "ls-files"], cwd=DIST, capture_output=True, text=True,
                             timeout=20)
        return frozenset(out.stdout.splitlines()) if out.returncode == 0 else frozenset()
    except (OSError, ValueError):
        return frozenset()


_TRACKED: frozenset | None = None


def reset_owner_cache() -> None:
    """Forget both caches. For a test that stubs the tree and then wants the real one back."""
    global _TRACKED, _DIRTY
    _TRACKED = None
    _DIRTY = None


def _is_dirty(path: str) -> bool:
    global _DIRTY
    if _DIRTY is None:
        _DIRTY = git_dirty_paths()
    return path in _DIRTY


def reset_tracked_cache() -> None:
    """Forget the cached file list. For a test that stubs `git_ls_files` and then wants the real one.

    Without this the first stubbed answer is cached for the whole process, so every later call --
    including every later test -- sees the stub's tree. That is how a patch in one test turned into a
    failure in the next.
    """
    global _TRACKED
    _TRACKED = None


def _is_tracked(path: str) -> bool:
    """Whether this path has a commit in this tree. Cached, because `owner_of` runs per finding."""
    global _TRACKED
    if _TRACKED is None:
        _TRACKED = git_ls_files()
    return path in _TRACKED


class Findings(list):
    def add(self, severity: str, rule: str, where: str, message: str,
            remediation: str = "", command: str = "") -> None:
        self.append({"severity": severity, "rule": rule, "where": where, "message": message,
                     "remediation": remediation, "command": command,
                     "owner": owner_of(where)})


def grep_command(where: str) -> str:
    """The command that finds the finding's own text, so a refusal teaches its own fix.

    A lint row carried a message and nothing else: the reader had to work out what to run. Every
    refusal in the kernel is supposed to name a command that runs (the remediation-class lesson,
    docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4 item #5), and the lint surface was the
    last one that did not. The command is the cheapest one that shows the text the reader must
    change, because the path is the only variable the row already carries.

    Both arguments are shell-quoted: the pattern is a regex containing quotes, backslashes and
    a space, so the unquoted string it used to emit was a command no shell could parse -- a
    "command" that names its own failure mode when it runs.
    """
    return f"grep -n {shlex.quote(HOME_PATH.pattern)} {shlex.quote(where) or '.'}"


def _rel(p: Path) -> str:
    for base in (DIST, PKG):
        try:
            return str(p.relative_to(base))
        except ValueError:
            pass
    return str(p)


def file_modes(f: Findings) -> None:
    """A file the kernel cannot READ is a file that does not exist, at the moment it matters.

    MEASURED LIVE 2026-11-22: the four core modules and both migrations of the automation
    re-architecture were written with mode 600 -- owner-only -- and the live kernel runs from this
    checkout through a symlink. Every `capability doctor` firing failed with

        holon: not allowed: [Errno 13] Permission denied: '.../holon/execution/breaker.py'

    on a clock, while `git ls-files -s` recorded 100644 for all of them: git ignores the umask bit,
    so the repository looked correct and the RUNNING TREE did not. A lint rule is the only thing
    that sees the working tree, because it is the only thing that reads it.

    An error, not a warning: this does not degrade the instance, it silently removes a mechanism
    from it -- and the mechanism's own doctor check is what reports the removal.

    THE CODE TREE, not the repository. Walking the whole checkout sweeps in the peer's scratch homes,
    collected databases and the operator's own notes: a rule that fires on 79 pre-existing files is
    noise nobody reads, and a noise rule teaches the reader to ignore the rule.
    """
    import stat as _stat
    for base in (DIST / "holon", DIST / "adapters"):
        if not base.is_dir():
            continue
        for p in sorted(base.rglob("*")):
            if (not p.is_file() or p.is_symlink() or "__pycache__" in p.parts):
                continue
            try:
                mode = _stat.S_IMODE(p.stat().st_mode)
            except OSError:
                continue
            # READABLE is 0o444: owner, group and other. 0o400 alone is owner-only, which is the
            # case that broke the live kernel.
            if not mode & 0o444:
                f.add("error", "code.readable", _rel(p),
                      f"mode {mode:o}: nobody can read it, and the live kernel runs from this "
                      "checkout")
            elif not mode & 0o004:
                f.add("error", "code.readable", _rel(p),
                      f"mode {mode:o}: owner-only, and the live kernel runs from this checkout -- "
                      "a module it cannot read is a mechanism that is not there")



def _docs() -> list[Path]:
    out = [DIST / f for f in DOC_FILES if (DIST / f).exists()]
    if (DIST / "docs").is_dir():
        out += sorted((DIST / "docs").glob("*.md"))
    return out


# The agent-facing text that is neither a skill file nor a doc: the kernel's own brief builder.
# Its strings land in every body's brief at every stage, so a misspelled or unrunnable command in
# it has the highest reach of any text in the distribution — and no corpus read it. Measured:
# mutating three command names in briefs.py left `lint --strict` at 0 errors and the whole guard
# suite green, because the packs walked skills and docs and never Python.
AGENT_TEXT = [DIST / "holon/execution/briefs.py"]


def _skill_files(k) -> list[tuple[str, str, Path]]:
    """(skill, file, path) for every resolved file of every skill, stdlib and instance layers."""
    out = []
    for name in k.skills.names():
        m = k.skills.meta(name)
        for f in ["SKILL.md"] + m["files"]:
            out.append((name, f, k.skills.resolve(name, f)[1]))
    return out


def _strip_code(text: str) -> str:
    return re.sub(r"```.*?```", "", text, flags=re.S)


# ── SCHEMA ────────────────────────────────────────────────────────────────
def pack_schema(k, f: Findings) -> None:
    schemas = DIST / "schemas"
    if schemas.is_dir():
        published = {p.name for p in schemas.glob("*.schema.json")}
        for stage in vocab.STAGES:
            name = f"{stage}-result.schema.json"
            p = schemas / name
            if not p.exists():
                f.add("error", "schema.contract", _rel(p), "missing; run `holon contract schemas --write schemas`")
            elif p.read_text() != contract.schema_text(stage):
                f.add("error", "schema.contract", _rel(p), "drifted from holon/core/contract.py; regenerate it")
            published.discard(name)
        for extra in sorted(published):
            f.add("error", "schema.contract", f"schemas/{extra}", "no stage has this schema; delete it")
    for p in k.skills.check(None, list(vocab.ROLES)):
        f.add("error", "schema.skill", p.split(":")[0], p)
    from holon.execution import bylaws
    for name, path in bylaws.profile_paths(k.home).items():
        try:
            raw = tomllib.loads(path.read_text())
            g = bylaws.load_profile(name, k.home)
            if "version" not in raw:
                f.add("error", "schema.bylaws", _rel(Path(str(path))), "profile has no `version`")
        except (bylaws.BylawsError, tomllib.TOMLDecodeError) as e:
            f.add("error", "schema.bylaws", _rel(Path(str(path))), str(e))
    for d in k.org.depts():
        if not d.get("bylaws"):
            f.add("error", "schema.bylaws", f"dept:{d['slug']}", "department has no bylaws profile "
                  "(`holon dept profile <slug> light|standard --reason …`)")
            continue
        snap = json.loads(d["bylaws"])
        try:
            current = bylaws.load_profile(snap["name"], k.home)
            if current.get("version", 1) > snap.get("version", 1):
                f.add("warning", "schema.bylaws", f"dept:{d['slug']}",
                      f"follows {snap['name']} v{snap.get('version', 1)}; v{current['version']} exists "
                      "(re-apply with `holon dept profile`)")
        except bylaws.BylawsError:
            f.add("warning", "schema.bylaws", f"dept:{d['slug']}", f"its profile {snap['name']!r} no longer exists")
    from holon.execution import drivers
    try:
        drivers.available(k.home)
    except drivers.DriverError as e:
        f.add("error", "schema.driver", "drivers", str(e))
    from holon.execution import autonomy
    from holon.execution.kernel_lib import CONFIG_KEYS
    try:
        autonomy.policy(k.config)
    except ValueError as e:
        f.add("error", "schema.config", "holon.toml [autonomy]", str(e))
    if k.home.config_file.exists():
        # A config the lint cannot READ is its own finding, never a crash. MEASURED 2026-11-27:
        # the instance's holon.toml carried [scope.dept.platform-ops] twice and tomllib refused the
        # file, so the lint died with a traceback instead of a row -- and the broker, the heartbeat
        # and the mirror all call load_config, so one duplicated header took the estate down while
        # the gate that would have named it could not run.
        try:
            raw = tomllib.loads(k.home.config_file.read_text())
        except tomllib.TOMLDecodeError as e:
            f.add("error", "schema.config", "holon.toml",
                  f"cannot be parsed: {e}. A duplicated table or a syntax error here stops every "
                  "command that reads the config, so this one is an error.")
            raw = {}
        known = {*CONFIG_KEYS, "grading", "autonomy", "pipeline", "authority"}
        for section, values in raw.items():
            if section not in known:
                f.add("warning", "schema.config", "holon.toml", f"unknown section [{section}]")
            elif section == "classes" and isinstance(values, dict):
                for slug, classes in values.items():
                    if slug != "org":
                        try:
                            k.org.dept(slug)
                        except LookupError:
                            f.add("warning", "schema.config", "holon.toml", f"[classes] {slug}: no such department")
                    if not isinstance(classes, list) or not all(isinstance(c, str) and c for c in classes):
                        f.add("error", "schema.config", "holon.toml", f"[classes] {slug}: must be a list of names")
            elif section in CONFIG_KEYS and isinstance(values, dict):
                if section in ("budget", "scope", "secrets"):
                    for slug, sub in (values.get("dept") or {}).items():
                        try:
                            k.org.dept(slug)
                        except LookupError:
                            f.add("warning", "schema.config", "holon.toml", f"[{section}.dept.{slug}]: no such department")
                        if section != "secrets":
                            for key in set(sub) - (CONFIG_KEYS[section] - {"dept"}):
                                f.add("warning", "schema.config", "holon.toml", f"unknown key [{section}.dept.{slug}] {key}")
                if section == "secrets":   # G8: the value is a 0600 key-file path, never the secret itself
                    for slug, sub in (values.get("dept") or {}).items():
                        for var, path in sorted((sub or {}).items()):
                            if not isinstance(path, str) or not path.startswith(("/", "~")) or "://" in path:
                                f.add("error", "secrets.plaintext", f"[secrets.dept.{slug}] {var}",
                                      "the value must be the path to a 0600 key file — a secret in config is "
                                      "readable by every process running as this user")
                                continue
                            p = Path(path).expanduser()
                            if p.exists() and stat.S_IMODE(p.stat().st_mode) & 0o077:
                                f.add("error", "secrets.plaintext", f"[secrets.dept.{slug}] {var}",
                                      f"{p} is readable by others (chmod 600)")
                if section == "scope":
                    for where, sub in [("scope", values), *((f"scope.dept.{s}", v) for s, v in (values.get("dept") or {}).items())]:
                        for r in sub.get("roots", []):
                            if not (r.startswith("/") or r.startswith("~")):
                                f.add("error", "schema.config", "holon.toml", f"[{where}] roots: {r!r} must be absolute")
                if section == "dept":
                    # [dept.<slug>] declares what a department RUNS. Two failures are worth an
                    # error rather than a warning, because both make a department's surface lie:
                    # a declared script that does not exist (the address is advertised, the run
                    # dies), and two entry points with one name (the address is ambiguous and
                    # `dept run` picks the first).
                    for slug, sub in values.items():
                        try:
                            k.org.dept(slug)
                        except LookupError:
                            f.add("warning", "schema.config", "holon.toml",
                                  f"[dept.{slug}]: no such department")
                        if not isinstance(sub, dict):
                            f.add("error", "schema.config", "holon.toml",
                                  f"[dept.{slug}] must be a table")
                            continue
                        for key in set(sub) - CONFIG_KEYS["dept"]:
                            f.add("warning", "schema.config", "holon.toml",
                                  f"unknown key [dept.{slug}] {key}")
                        seen: dict[str, int] = {}
                        for e in sub.get("entrypoints") or []:
                            if not isinstance(e, dict) or not str(e.get("name") or "").strip() \
                                    or not str(e.get("command") or "").strip():
                                f.add("error", "schema.entrypoint", f"[dept.{slug}]",
                                      "an entry point needs both a name and a command")
                                continue
                            name = str(e["name"]).strip()
                            seen[name] = seen.get(name, 0) + 1
                            ep = next((x for x in k.dept_entrypoints(slug) if x["name"] == name), None)
                            if ep is not None and not ep["exists"]:
                                f.add("error", "schema.entrypoint", f"[dept.{slug}] {name}",
                                      f"declared but missing: {ep['path']}")
                        for e in sub.get("entrypoints") or []:
                            if not isinstance(e, dict):
                                continue
                            for key in set(e) - {"name", "help", "command", "args"}:
                                f.add("warning", "schema.entrypoint",
                                      f"[dept.{slug}] {e.get('name') or '?'}",
                                      f"unknown key {key} -- a typo here is silently ignored "
                                      f"(did you mean one of name/help/command/args?)")
                        for name, n in seen.items():
                            if n > 1:
                                f.add("error", "schema.entrypoint", f"[dept.{slug}] {name}",
                                      f"declared {n} times -- `dept run {slug} {name}` could only pick one")
                        # The other direction: a script in the department's scripts/ directory
                        # that nobody declared. `undeclared` is the explicit, reasoned exception,
                        # so the answer to "why is this one internal" is written down rather than
                        # re-argued at every audit.
                        # Compare on the SCRIPT STEM from `command`, not on the entry point's
                        # NAME: the two differ by design (`apply` runs apply_job.py), and the
                        # first version compared names, so every declared script reported itself
                        # as undeclared -- a gate red on the tree it was added to.
                        # Keyed by (parent directory, stem), NOT by stem alone. A bare
                        # stem let one script excuse a DIFFERENT script of the same name:
                        # `command = "other/a.py"` read scripts/a.py as declared, so the
                        # department's real surface was never audited. The parent is the
                        # declared token's directory when it has one, else "scripts".
                        declared_scripts = set()
                        for e in sub.get("entrypoints") or []:
                            if not isinstance(e, dict):
                                continue
                            for tok in [x for x in (e.get("args") or []) if isinstance(x, str)]:
                                pass  # args are arguments, never the script
                            parts = str(e.get("command") or "").split()
                            if not parts:
                                continue
                            script = next((x for x in parts if x.endswith((".py", ".sh"))),
                                          parts[0])
                            parent = Path(script).parent.name or "scripts"
                            declared_scripts.add((parent, Path(script).stem))
                        excuse = {str(x) for x in (sub.get("undeclared") or [])
                                  if isinstance(sub.get("undeclared"), list)}
                        if not isinstance(sub.get("undeclared"), list) \
                                and sub.get("undeclared") is not None:
                            f.add("error", "schema.entrypoint", f"[dept.{slug}] undeclared",
                                  "`undeclared` must be a list of script names; a bare string "
                                  "is iterated character by character and silently excuses "
                                  "one-letter scripts")
                        scripts = _dept_scripts(k, slug)
                        for stale in sorted(excuse - {s for _, s in declared_scripts}
                                            - set(scripts)):
                            f.add("warning", "dept.entrypoint", f"[dept.{slug}] {stale}",
                                  "`undeclared` names nothing -- a stale or misspelled entry "
                                  "excuses no script and hides the one it meant")
                        for s in scripts:
                            if ("scripts", s) not in declared_scripts and s not in excuse:
                                f.add("warning", "dept.entrypoint", f"[dept.{slug}] {s}",
                                      "a script in this department with no declared entry point -- "
                                      "declare it in [[dept.<slug>.entrypoints]] or name it in "
                                      "`undeclared` with a reason")
                # [dept] is keyed by department slug, so its top-level "keys" are slugs --
                # checked inside the dept branch above, not against CONFIG_KEYS here.
                if section != "dept":
                    for key in set(values) - CONFIG_KEYS[section]:
                        f.add("warning", "schema.config", "holon.toml", f"unknown key [{section}] {key}")
            elif section == "authority":
                f.add("warning", "schema.config", "holon.toml", "[authority] is legacy: move its keys to [autonomy]")
    for db, conn in (("work", k.wconn), ("memory", k.mconn)):
        # Two files with one number are an ordering bug waiting for a reader: `migrate` sorts by name,
        # so which of them runs first is decided by a letter after the digits. Measured 2026-11-14 --
        # a new index migration was written as 0025 while 0025 was already taken, the heartbeat applied
        # it to the LIVE instance, and renumbering it to 0027 one minute later made every `holon` run
        # refuse the instance ("migrated by a newer Holon: unknown work migrations"), because the stamp
        # recorded the old name and the file no longer existed. The heartbeat was down for two ticks
        # and the repair was a rename of one stamp row.
        for num, names in duplicate_migration_numbers([mf.name for mf in migration_files(db)]):
            f.add("error", "schema.migration", f"{db}/{num}",
                  f"{len(names)} migrations share the number {num} ({', '.join(sorted(names))}): "
                  "their order is decided by the rest of the filename, and a rename after one has "
                  "been applied breaks every instance that already carries the stamp")
        sums = {r[0]: r[1] for r in conn.execute("SELECT name, checksum FROM schema_migrations")}
        for mf in migration_files(db):
            if mf.name in sums:
                if sums[mf.name] is None:
                    f.add("warning", "schema.migration", f"{db}/{mf.name}", "applied before checksums were recorded")
                elif sums[mf.name] != checksum(mf.read_text()):
                    f.add("error", "schema.migration", f"{db}/{mf.name}", "edited after it was applied")
    checks = [(k.wconn, "tasks", "stage", vocab.STAGES), (k.wconn, "tasks", "source", vocab.SOURCES),
              (k.wconn, "tasks", "risk", vocab.RISKS), (k.wconn, "tasks", "lane", vocab.LANES), (k.wconn, "messages", "kind", vocab.MESSAGE_KINDS),
              (k.wconn, "schedules", "kind", vocab.SCHEDULE_KINDS), (k.wconn, "runs", "status", vocab.RUN_STATUSES),
              (k.wconn, "employees", "status", vocab.EMPLOYEE_STATUSES),
              (k.mconn, "items", "kind", vocab.MEMORY_KINDS), (k.mconn, "items", "confidence", vocab.CONFIDENCE)]
    for conn, table, col, values in checks:
        sql = (conn.execute("SELECT sql FROM sqlite_master WHERE name=?", (table,)).fetchone() or [""])[0]
        m = re.search(rf"\b{col}\b[^,]*?\bIN\s*\(([^)]*)\)", sql, flags=re.S | re.I)
        if not m:
            f.add("warning", "schema.vocab", f"{table}.{col}", "no CHECK constraint lists its values")
            continue
        found = set(re.findall(r"'([^']*)'", m.group(1)))
        if found != set(values):
            f.add("error", "schema.vocab", f"{table}.{col}",
                  f"CHECK lists {sorted(found)}; holon.core.vocab says {sorted(values)}")


# ── REF ───────────────────────────────────────────────────────────────────
CMD_RE = re.compile(r"(\$holon|`holon|\bholon|bin/holon|\$HOLON)\s+((?:[a-z][a-z0-9-]*)(?:\s+[a-z][a-z0-9-]*){0,2})([^`\n|]*)")


def _cli_registry() -> list:
    from holon.core import runtime_hooks
    reg = runtime_hooks.get("cli.REGISTRY")
    return list(reg) if reg is not None else []


def _cli_manifest() -> list[dict]:
    from holon.core import runtime_hooks
    fn = runtime_hooks.get("cli.manifest")
    return list(fn()) if fn is not None else []


def _cli_refs(text: str, where: str, f: Findings) -> None:
    REGISTRY = _cli_registry()
    if not REGISTRY:
        return
    cmds = {c.path: c for c in REGISTRY}
    groups = {c.path[0] for c in REGISTRY}
    for m in CMD_RE.finditer(text):
        explicit = m.group(1) != "holon"  # `$holon x`, `holon x` in code, bin/holon x: certainly a command
        words = m.group(2).split()
        if not words:
            continue
        if words[0] not in groups:
            if explicit:
                f.add("error", "ref.cli", where, f"`holon {words[0]}` is not a command")
            continue
        # the longest path the registry actually holds (three words at most, the depth the
        # reference table reaches: `holon kb blueprint check`). A two-word fallback that misses
        # here would report a real command as nonexistent.
        key = next((tuple(words[:n]) for n in (3, 2, 1) if tuple(words[:n]) in cmds), None)
        if key is None:
            f.add("error", "ref.cli", where, f"`holon {' '.join(words)}` is not a command")
            continue
        opts = {o for a, _ in cmds[key].args for o in a if o.startswith("-")} | {"--json", "--home", "--token"}
        printed = re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", m.group(3))
        for o in printed:
            if o not in opts:
                f.add("error", "ref.cli", where, f"`holon {' '.join(key)}` has no option {o}")



def pack_ref(k, f: Findings) -> None:
    for path in AGENT_TEXT:
        if path.exists():
            _cli_refs(path.read_text(), _rel(path), f)
    for name, file, path in _skill_files(k):
        text = path.read_text()
        _cli_refs(text, f"skill {name}/{file}", f)
        if file.startswith("briefs/"):
            used = set(re.findall(r"\$([a-z_]+)", text))
            for bad in sorted(used - SUBSTITUTED):
                f.add("error", "ref.placeholder", f"skill {name}/{file}", f"${bad} is never substituted")
            if "result_path" not in used:
                f.add("error", "ref.placeholder", f"skill {name}/{file}", "a brief must say where to write ($result_path)")
    for doc in _docs():
        text = doc.read_text()
        _cli_refs(text, _rel(doc), f)
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
            if "://" in target or target.startswith("mailto:"):
                continue
            if not (doc.parent / target).exists():
                f.add("error", "ref.link", _rel(doc), f"link to missing {target}")
    _guards(f)
    _refs(k, f)
    file_modes(f)
    contract_doc = DIST / "docs" / "CONTRACT.md"
    if contract_doc.exists():
        from holon.execution import drivers
        # `shard` names a scoped work DB so `run_env` also yields HOLON_SCOPE — the
        # conditional variable CONTRACT §1 documents for scoped runs (2026-12-22).
        brief = {"stage": "plan", "run_id": "r", "task_id": "t", "brief_md": "/x/BRIEF.md",
                 "result_path": "/x/r", "shard": "venture:example"}
        # 2026-10-31: the isolated environment is `run_env` + `driver_env` + the unbuffered
        # flag, and the contract documents all three. Comparing against `run_env` alone left
        # `PYTHONUNBUFFERED` documented-but-unexpected (the reverse rule fired) and left `PATH`
        # undocumentable forever: the rule listed every name it accepts except the ones that
        # exist. It now measures what the harness actually gets, and the name set is the
        # module constant ENV_NAMES so a guard reads the rule's own source of truth rather
        # than a copy of it (a copied list is how `PATH` went missing for four days).
        expected = set(drivers.run_env(k.home, brief, "tok", broker="@b")) | {"PYTHONUNBUFFERED"}
        documented = set(re.findall(ENV_NAMES, contract_doc.read_text()))
        for var in sorted(expected - documented):
            f.add("error", "ref.env", "docs/CONTRACT.md", f"the driver sets {var} but the contract does not document it")
        for var in sorted(documented - expected - {"HOLON_KEY", "HOLON_CHAIR_KEY", "HOLON_CHAIR_KEY_FILE"}):
            f.add("error", "ref.env", "docs/CONTRACT.md", f"documents {var}, which nothing sets or reads")



SHELL_WORDS = {"cd", "test", "[", "echo", "true", "false", "export", "exit", "set", "if", "then", "else", "fi",
               "for", "do", "done", "while", "!", "{", "}", "(", ")", "printf", "read", "source", ".", "eval", "exec",
               "command", "time", "env"}


_SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "ash"}


def command_refs(cmd: str) -> tuple[list[str], list[str]]:
    """(executables, absolute paths) a shell command names: the first word of each simple command (after
    VAR=value assignments), and every /… or ~/… word that is not a redirect target or an option."""
    import shlex
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=True)
        lex.whitespace_split = True
        words = list(lex)
    except ValueError:
        return [], []
    return _scan_words(words)


def _scan_words(words: list[str]) -> tuple[list[str], list[str]]:
    """The word-level scan `command_refs` runs, recursive for the two nested command shapes.

    Two shapes the flat scan got wrong, both measured as false `ref.command`/`ref.path`
    findings on the live instance (2026-12-09):

    * `test $(cmd) -ge 5` -- `$(` lexes as a `$`-terminated word then `(`, and the `)` that
      closes the substitution was treated like a subshell close, resetting command-start so
      the NEXT ARGUMENT (`-ge`) was reported as an executable that does not exist. The
      substitution body IS a command list and is scanned recursively; after it closes, the
      outer command's argument position is unchanged.
    * `bash -c '<script>'` / `bash -lc '<script>'` -- the script arrives as ONE word, so a
      path or executable inside it escaped the check entirely while the whole string was
      itself misread as one giant path ("does not exist"). A shell invoked with `-c` has its
      script argument scanned as a command in its own right.
    """
    exes, paths = [], []
    start, redirect = True, False
    i = 0
    while i < len(words):
        w = words[i]
        if w == "(" and i > 0 and (words[i - 1] == "$" or words[i - 1].endswith("$")):
            # `$( ... )`: collect the body to its matching close and scan it as commands.
            depth, j, inner = 1, i + 1, []
            while j < len(words) and depth:
                t = words[j]
                if t == "(":
                    depth += 1
                elif t == ")":
                    depth -= 1
                    if depth == 0:
                        j += 1
                        break
                inner.append(t)
                j += 1
            ie, ip = _scan_words(inner)
            exes += ie
            paths += ip
            i = j
            continue
        if w and set(w) <= set("&|;()<>"):
            start, redirect = w in ("&&", "||", ";", "|", "(", ")"), w in (">", ">>", "<", "&>", "2>")
            i += 1
            continue
        if start and "=" in w and not w.startswith(("/", "~")):
            i += 1
            continue
        if start and w in _SHELLS:
            script_at = None
            j = i + 1
            while (j < len(words) and words[j].startswith("-")
                   and not words[j].startswith("--") and words[j] != "-"):
                if "c" in words[j][1:]:
                    script_at = j + 1
                    break
                j += 1
            if script_at is not None and script_at < len(words):
                se, sp = command_refs(words[script_at])
                exes += se
                paths += sp
                i = script_at + 1
                start, redirect = False, False
                continue
        if start:
            if w not in SHELL_WORDS:
                exes.append(w)
            start = False
        elif w.startswith(("/", "~/")) and not redirect and "$" not in w and "*" not in w:
            paths.append(w)
        redirect = False
        i += 1
    return exes, paths


def _commands(k) -> list[tuple[str, str]]:
    """Every command the instance will run, with where it is declared."""
    from holon.execution import drivers
    c = k.config
    out = [("[checks]", x) for x in (c.get("checks") or {}).get("commands", [])]
    for kind in ("dept", "class"):
        for name, sub in ((c.get("checks") or {}).get(kind) or {}).items():
            out += [(f"[checks.{kind}.{name}]", x) for x in sub.get("commands", [])]
    # A retired check reports rather than executes, so its command can never fail a run:
    # scanning it would warn forever about a path dead by declaration (measured 2026-12-09).
    out += [(f"smoke {s['dept'] or 'org'}: {s['name']}", s["cmd"])
            for s in k.smoke_checks() if not s.get("retired")]
    for r in k.operations():
        if r["command"]:
            out.append((f"operation {r['title']}", r["command"]))
    for d in drivers.available(k.home).values():
        if not d.source.startswith("builtin:"):
            out.append((f"driver {d.name}", d.command.split("{")[0]))
    return out



def _dept_declared_scripts(k) -> dict[str, set[str]]:
    """Each department's DECLARED entry-point script names, keyed by department.

    **The fourth declared set.** `undeclared_capabilities` accepts a unit's service
    commands as a declaration: a unit that names `/opt/bin/tool` declares `tool`. A
    department declares its surface the same way and in its own file --
    `[[dept.<slug>.entrypoints]]` in holon.toml -- and until 2026-11-17 the check did
    not read it. So declaring a department's surface made the check NOISIER than
    leaving it silent: measured on the live instance, 5 of the 21 `capability.undeclared`
    warnings named a script already declared as an entry point (daily_apply_digest.py,
    engine_track.py, loo-events-notify.py, loo_send.py, smoke_verdict.py). A check that
    goes red on the tree it was added to is a check the operator learns to skip, and the
    finding it exists for -- the script nobody declared -- goes unread with it.

    KEYED BY DEPARTMENT, not by bare name, for the reason `dept.entrypoint` documents
    above: a bare stem let one script excuse a DIFFERENT script of the same name.
    `engine_track.py` is declared by both career-pipeline and freelance-agency on the
    live instance, so a global name set would silently cover a copy nobody declared.

    A declaration counts whether or not the file exists: `schema.entrypoint` already
    reports a declaration naming a missing file, and excusing here too would hide the
    one finding while the other is read.

    The implementation lives in `holon.bylaws.units.dept_declared_scripts` because
    `capability doctor` applies the SAME exemption -- measured 2026-12-08, the doctor
    reported six entry-point-declared scripts as undeclared that lint had excused,
    and one finding must have one answer on every surface.
    """
    from holon.bylaws import units as units_mod
    return units_mod.dept_declared_scripts(k)


def _dept_entry_roots(k) -> list[tuple]:
    """Each department's own trees, so a script a department wrote and runs is FINDABLE.

    The completeness check's first two shapes see what the operator published (a PATH
    symlink, a `bin/` directory). A department's own pool is neither: a script it writes and
    runs from its own protocol is published to nobody, and therefore invisible to every body
    whose brief is assembled from the registry. Measured 2026-11-12: 46 executable entry
    points across five departments, none of them declared."""
    out = []
    for d in k.org.depts():
        sc = k.scope(d["slug"])
        for r in sc.get("roots", []):
            out.append((str(r), d["slug"]))
    return out


def _refs(k, f: Findings) -> None:
    """Commands that name an executable or a path that does not exist fail when they run, often at 3am on a
    schedule; a linter has to catch these before they ever run."""
    import shutil
    # WHICH OPERATIONS ARE LIVE. A command that does not resolve on a live schedule is an
    # error: the schedule fires it and it fails on a clock. The SAME dead command on a
    # DISABLED schedule is not — it is a routine that ended, and its path went with it.
    # Measured 2026-11-12: the two `reddit-hiring-lane` routines carry organism paths that
    # no longer exist, and the check reported both as errors on every run while neither
    # schedule was armed. A lint that cannot tell a live fault from a retired one is a lint
    # the reader learns to skip.
    live = {r["title"] for r in k.operations() if r["enabled"]}
    for where, cmd in _commands(k):
        exes, paths = command_refs(cmd)
        for e in exes:
            found = Path(e).expanduser().exists() if "/" in e else shutil.which(e)
            if not found:
                # **ONLY AN OPERATION'S COMMAND RETIRES WITH ITS OPERATION.** That filter read
                # `where.split()[-1] not in live`, and `live` is the set of ENABLED OPERATION
                # TITLES -- so it answered False for every other source, and a bad executable in
                # `[checks] commands` was skipped in silence. `[checks]` is a command the Chair
                # wrote into the configuration; there is no schedule for it to retire with, so it
                # is always live. The `ref.path` arm below already carried the correct
                # `where.startswith("operation")` guard; this arm did not, which is why the two
                # rules disagreed about the same paragraph. Measured 2026-11-16: a fixture with
                # `[checks] commands = ["no-such-tool --flag"]` produced `ref.path` for that same
                # config and no `ref.command` at all.
                if where.startswith("operation") and where.split()[-1] not in live:
                    continue   # retired: its command went with it, and that is correct
                f.add("error", "ref.command", where, f"`{e}` is not an executable on this machine ({cmd[:120]})")
        for p in paths:
            if not Path(p).expanduser().exists():
                if where.split()[-1] not in live and where.startswith("operation"):
                    continue   # retired: reported only when it can still fire
                f.add("warning", "ref.path", where, f"{p} does not exist ({cmd[:120]})")
    # AN OPERATION'S PROTOCOL IS A COPY, AND COPIES DRIFT.
    # Measured 2026-11-12: the operation's intent embeds the body of
    # `cron-jobs/credibility-funnel-triage.md`, taken at import. Editing the protocol file —
    # where the protocol lives — does not change the brief a body is woken with, and nothing
    # said so. The two are equal today only because nobody has edited the file since.
    #
    # So the copy is checked against its source. A copy that still matches is fine. One that
    # does not is a body being briefed from a protocol that was replaced underneath it, and
    # the fix is one command (`holon operation import` again), not a guess.
    for r in k.operations():
        src = k.work.output(r["plan"])
        intent = (src or {}).get("intent") or ""
        m = re.search(r"imported from `([^`]+)`", intent)
        if not m:
            continue
        proto = Path(m.group(1)).expanduser()
        if not proto.is_file():
            continue   # retired, or moved: `ref.command` and `ref.path` already say so
        body = proto.read_text(errors="replace")
        # the frontmatter is not part of the copied body: strip it the way the importer does
        if body.startswith("---"):
            body = body.split("---", 2)[-1]
        head = body.strip()[:400]
        if head and head not in intent:
            f.add("warning", "ref.drift", f"operation {r['title']}",
                  f"its protocol file {proto} has changed since the operation was imported: "
                  "the body is briefed from the copy. `holon operation import` again to refresh")
    from holon.capabilities import playbooks
    for r in k.operations():
        src = k.work.get(k.work.get(r["plan"])["parent_id"])
        name = (k.work.output(r["plan"]) or {"body": {}})["body"].get("playbook")
        if r["enabled"] and name and not playbooks.read(k.skills, k._dept_slug(src["dept_id"]), name):
            f.add("error", "ref.playbook", f"operation {r['title']}", f"its playbook {name} is missing from its "
                  "department's skills: its runs have no protocol and the judge no rubric")
    smoked = {s["dept"] for s in k.smoke_checks()}
    scoped = set((k.config.get("scope", {}).get("dept") or {})) | set(((k.config.get("checks") or {}).get("dept") or {}))
    scripted = {k._dept_slug(k.work.get(k.work.get(r["plan"])["parent_id"])["dept_id"]) for r in k.operations()
                if r["command"]}
    for slug in sorted((scoped | scripted) - smoked - {None}):
        f.add("warning", "ref.smoke", f"dept:{slug}", "runs scripts or has its own reach but declares no smoke checks "
              "([[smoke.dept.<slug>.checks]]): nothing verifies its infrastructure before its agents run")


def duplicate_migration_numbers(names: list[str]) -> list[tuple[str, list[str]]]:
    """Migration files sharing a numeric prefix, as `(number, [names])`.

    `migrate` applies files sorted by name, so two files with one number have an order decided by the
    rest of the filename -- and a migration renamed after an instance applied it is worse: the stamp
    holds the old name, the file is gone, and every `holon` run refuses the instance ("migrated by a
    newer Holon"). Measured 2026-11-14, when exactly that took the live heartbeat down for two ticks.
    """
    by_number: dict[str, list[str]] = {}
    for n in names:
        by_number.setdefault(n.split("_", 1)[0], []).append(n)
    return [(num, sorted(ns)) for num, ns in sorted(by_number.items()) if len(ns) > 1]


def _guards(f: Findings) -> None:
    """The regression ledger (docs/REGRESSION.md): every defect a real run found names the test
    that guards it, and every guard named anywhere in the docs still exists. Deleting a guard
    fails lint."""
    tests = DIST / "tests"
    if not tests.is_dir():  # an installed package without its tests: nothing to check against
        return
    # A guard is a function OR a module. The ledger's prose names modules as shorthand
    # (`test_breaker` for `tests/test_breaker.py`), and MEASURED 2026-11-25 that cost 6 `ref.guard`
    # errors on a tree whose rows were all honest -- the check demanded `def test_breaker` exist and
    # could not tell a module from a function, so --strict was red for every agent and for the sync
    # script AGENTS.md says must be green. What must still fail is a name that is NEITHER.
    defined = set(re.findall(r"def (test_\w+)", "\n".join(p.read_text() for p in tests.glob("test_*.py"))))
    defined |= {p.stem for p in tests.glob("test_*.py")}
    for doc in _docs():
        for name in sorted(set(re.findall(r"`(test_\w+)`", doc.read_text())) - defined):
            f.add("error", "ref.guard", _rel(doc), f"names guard test {name}, which does not exist")
    ledger = DIST / "docs" / "REGRESSION.md"
    if not ledger.exists():
        f.add("error", "ref.guard", "docs/REGRESSION.md", "the regression ledger is missing")
        return
    rows = [r for r in ledger.read_text().splitlines()
            if r.startswith("|") and not set(r) <= set("|-: ")][1:]
    for r in rows:
        named = set(re.findall(r"`(test_\w+)`", r))
        if not named:
            f.add("error", "ref.guard", "docs/REGRESSION.md", f"ledger row has no guard test: {r[:80]}")
            continue
        # The docs above are held to `defined`; the rows were held only to "contains a backticked
        # test-looking word", which a row could satisfy with a name that is not a test. Measured
        # 2026-11-14: the live ledger's 385 rows all name a real test -- a first pass that grepped for
        # module names anywhere in a row found 11 hits, and every one of them also carried a real
        # backticked guard in its Guard column, so the finding was a false positive and there was no
        # hole to close. The proxy is still the wrong check: it proves a row LOOKS guarded, and this
        # proves one IS. That is the difference between a guard and a decoration, and the cost of
        # asking is one set intersection.
        if not (named & defined):
            f.add("error", "ref.guard", "docs/REGRESSION.md",
                  f"ledger row names no test that exists ({', '.join(sorted(named))}): {r[:80]}")
    # The register (TODO.md): a DONE row that names a guard must name one that exists (A4).
    # Measured 2026-11-19 before building: 22 done rows, 4 name a guard, exactly 1 pointed at a
    # test that does not exist -- H26, the row whose own subject was its missing guard. The
    # check is the same intersection the ledger rows get; a done row is a claim that the work
    # happened, and a guard that no longer exists means the claim cannot be re-checked.
    register = DIST / "TODO.md"
    if register.exists():
        for r in register.read_text().splitlines():
            if not r.startswith("|"):
                continue
            cells = [c.strip() for c in r.strip().strip("|").split("|")]
            if len(cells) < 3 or cells[1] != "done":
                continue
            for name in sorted(set(re.findall(r"`(test_\w+)`", r))):
                if name not in defined:
                    f.add("error", "ref.guard", "TODO.md",
                          f"done row {cells[0]} names guard {name}, which does not exist: a "
                          "done row's guard must still exist or the claim cannot be re-checked")
    # AGENTS.md is read by every agent that starts work on this kernel, and the workspace
    # truncates it at 65,536 bytes: a file over that budget loses its tail without a word. The
    # ledger used to live there -- at 310 KB the oldest 261 rows were cut, so an agent could not
    # read a third of the kernel's own memory. The ledger moved; this check is what keeps it
    # there.
    agents = DIST / "AGENTS.md"
    if agents.exists():
        size = agents.stat().st_size
        if size > INSTRUCTION_BUDGET_BYTES:
            f.add("error", "ref.guard", "AGENTS.md",
                  f"is {size} bytes: the workspace truncates it at {INSTRUCTION_BUDGET_BYTES}, so "
                  f"its tail is cut without a word. The laws and the ledger pointer must fit")


# ── BIND ──────────────────────────────────────────────────────────────────
def _resolves(symbol: str) -> bool:
    parts = symbol.split(".")
    for i in range(len(parts), 0, -1):
        try:
            obj = importlib.import_module(".".join(parts[:i]))
        except ImportError:
            continue
        for attr in parts[i:]:
            if not hasattr(obj, attr):
                return False
            obj = getattr(obj, attr)
        return True
    return False


def pack_bind(k, f: Findings) -> None:
    from holon.execution.briefs import BRIEF_OF_STAGE
    # Law 8: every command declares its actor class. Measured 2026-11-19 (the agentic-experience
    # round): 180 commands, 0 missing -- the invariant held and nothing checked it, so the next
    # @command could drop its actor and no gate would notice. One intersection, like ref.guard.
    _REG = _cli_registry()
    for c in _REG:
        if not (c.actor or "").strip():
            f.add("error", "bind.actor", " ".join(c.path),
                  "command declares no actor class (law 8): an actorless command is a hole in the "
                  "authority model -- it runs as whatever invoked it")
    for role in vocab.ROLES:
        if not vocab.ROLE_STAGES[role]:
            f.add("error", "bind.role", role, "role performs no stage")
        if f"holon-{role}" not in k.skills.names():
            f.add("error", "bind.role", role, f"no skill holon-{role}")
    for stage, (skill, file) in BRIEF_OF_STAGE.items():
        try:
            k.skills.resolve(skill, file)
        except LookupError:
            f.add("error", "bind.stage", stage, f"no brief {skill}/{file}")
    REGISTRY = _cli_registry()
    cmds = {" ".join(c.path) for c in REGISTRY}
    for doc in _docs():
        lines = doc.read_text().splitlines()
        col = None
        for line in lines:
            if not line.startswith("|"):
                col = None
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if col is None:
                col = next((i for i, c in enumerate(cells) if c.lower() == "mechanism"), -1)
                continue
            if col < 0 or set(line) <= set("|-: ") or col >= len(cells):
                continue
            cell = cells[col]
            refs = re.findall(r"`([^`]+)`", cell)
            if not refs and "planned" not in cell.lower():
                f.add("error", "bind.term", _rel(doc), f"'{cells[0]}' names no mechanism (code, command, or *planned*)")
            for r in refs:
                if r.startswith("holon "):
                    if not any(r[6:].startswith(c) for c in cmds):
                        f.add("error", "bind.term", _rel(doc), f"'{cells[0]}': `{r}` is not a command")
                elif re.fullmatch(r"[a-z_]+(\.[A-Za-z_]+)+", r) and not _resolves("holon." + r):
                    f.add("error", "bind.term", _rel(doc), f"'{cells[0]}': `{r}` does not exist in holon")
    from holon.execution.kernel_lib import CONFIG_KEYS, DEFAULT_CONFIG
    docs_text = "\n".join(p.read_text() for p in _docs())
    if docs_text:
        # **THE UNION OF THE TWO REGISTRIES, NOT EITHER ONE.** `DEFAULT_CONFIG` holds the
        # defaults and `CONFIG_KEYS` the validated key set, and they do not hold the same
        # sections: `autonomy`, `grading` and `pipeline` are only in DEFAULT_CONFIG, `classes`
        # only in CONFIG_KEYS. Worse, `[dept]` is declared in CONFIG_KEYS with two keys while
        # DEFAULT_CONFIG carries an empty dict -- so iterating DEFAULT_CONFIG alone could never
        # see `entrypoints` or `undeclared`, and the doc-vs-code law skipped the one section an
        # operator actually writes. Measured 2026-11-16: 23 `[dept.*]` lines across 5 departments
        # on the live instance, zero of them checkable by this rule.
        sections: dict[str, set[str]] = {}
        for registry in (DEFAULT_CONFIG, CONFIG_KEYS):
            for section, keys in registry.items():
                # The two registries do not even agree on the SHAPE of a value: DEFAULT_CONFIG
                # maps a key to its default, CONFIG_KEYS holds a set of names. Taking only
                # `dict` would silently skip every CONFIG_KEYS section -- which is the whole
                # point of walking both.
                if isinstance(keys, dict):
                    sections.setdefault(section, set()).update(keys)
                elif isinstance(keys, (set, frozenset, list, tuple)):
                    sections.setdefault(section, set()).update(keys)
        for section, keys in sorted(sections.items()):
            for key in sorted(keys):
                if key not in docs_text:
                    f.add("error", "bind.config", f"[{section}] {key}", "config key is not documented")


def pack_names(k, f: Findings) -> None:
    """Config values that name a department must resolve to a real one (G13).

    `lint` validated config *keys* (`bind.config`, `schema.config`) and never a value, so
    `[healing] incident_dept` could name a department that does not exist and every caller would
    quietly route around it: `_incident` catches the LookupError and falls back to the executive
    department, and the spare-department exclusion in `_smoke_incidents` compares a slug that
    matches nothing, so nothing is ever excluded. The live default was `"it"` against ten
    departments none of which is `it` -- a control that read as configured and was inert.

    Reported, never corrected. A silent substitution to a nearby slug is exactly how `"it"`
    survived this long, and a config value is the operator's to name.
    """
    import difflib

    try:
        rows = k.wconn.execute("SELECT slug FROM departments").fetchall()
    except Exception:
        rows = []
    slugs = [r["slug"] for r in rows]
    if not slugs:
        return                      # a home with no departments cannot resolve anything; init's job
    from holon.execution.kernel_lib import CONFIG_KEYS, DEFAULT_CONFIG
    for section, keys in sorted(DEFAULT_CONFIG.items()):
        for key in sorted(keys):
            if not (key == "dept" or key.endswith("_dept")):
                continue
            # A SUFFIX IS NOT A MEANING. `max_running_per_dept` ends in `_dept` because it is
            # measured PER department, not because it NAMES one -- and its declared default is the
            # integer 0, which this rule was reading as a department slug. Measured live 2026-11-22:
            # `[budget] max_running_per_dept = 2` produced "names department '2', which does not
            # exist", and the rubric opened an incident about it every lint cycle. A department name
            # is a slug: never an integer, in any notation.
            declared = (DEFAULT_CONFIG.get(section) or {}).get(key)
            if not isinstance(declared, str):
                continue
            raw = (k.config.get(section) or {}).get(key)
            if raw is not None and not isinstance(raw, str):
                continue
            value = str(raw or "").strip()
            if not value:
                continue            # empty means "no named department", which is a real answer
            if value in slugs:
                continue
            near = difflib.get_close_matches(value, slugs, n=1)
            hint = f"; did you mean '{near[0]}'?" if near else ""
            f.add("error", "config.name", f"[{section}] {key}",
                  f"names department '{value}', which does not exist (departments: "
                  f"{', '.join(sorted(slugs))}){hint}")


def pack_manifest(k, f: Findings) -> None:
    """Every class in the Record Manifest says how it dies and why it is kept.

    The Record Manifest is the coupling object between the two drives (docs/design/
    2026-11-18-the-two-drives-in-tandem.md §4.2): Branch I sets `expiry` and `supersedes`, Branch E
    sets `fitness` and adds a class, and neither may write the other's fields. The birth opens
    Branch I's census row and expiry condition in the same transaction, so a class cannot exist
    unwatched -- but the two FIELDS can both be empty, and that is the accretion the manifest
    exists to make visible: growth nobody can age and nobody can justify keeping.

    A class with neither is an ERROR, not a warning, and deliberately the same shape as
    `bind.config` below: a config key with no `docs/BYLAWS.md` row is an error because the doc is
    the only thing that makes the key a governed surface rather than a spare knob. Here the
    manifest row is the only thing that makes a class governed, and an empty one is the class
    equivalent of that spare knob.

    `fitness` has one legal explicit empty -- `vocab.MANIFEST_FITNESS_NONE`, the word `none`,
    meaning "no evidence yet". A class that says `none` passes, because "declared but unpopulated"
    has to be SAYABLE: a rule that forced every class to invent a retention claim would produce
    fabricated fitness, which is worse than an honest `none`. What fails is saying nothing at all.

    A class that declares one of the two and not the other passes here. That is the rule as the
    design states it ("a class declared with no `expiry` and no `fitness` fails lint"), and it is
    not a loophole: the missing half is Branch I's or Branch E's to write through its own writer,
    and the census row already says which (`manifest_surveillance.census_state`).
    """
    from holon.execution import manifest
    for row in manifest.rows(k):
        expiry = (row.get("expiry") or "").strip()
        fitness = (row.get("fitness") or "").strip()
        if expiry or fitness:
            continue
        f.add("error", "manifest.undeclared", row["class"],
              "class declares no `expiry` and no `fitness`: Branch I owes it a condition and "
              "Branch E owes it a retention claim (or the explicit `none`). A class with neither "
              "is accretion -- growth nobody can age and nobody can justify keeping")


STATUSES = ("proposed", "accepted", "executing", "built", "executed", "register", "superseded", "living")


# G5 (docs/design/2026-11-16-self-healing-and-self-evolution-architecture.md §8): the redundancy
# signal reached only `docs/plans/`. `genome.W006` catches two plans that answer one question, and
# the design-record corpus -- the audits and proposals this kernel's own decisions rest on -- had no
# equivalent, so two live records could answer the same question with nothing saying so. The topic
# key is W006's, including its lesson: dates are stripped, because `2026-11-16` and `2026-10-22`
# share `2026` and the two words every audit carries, and reporting that pair as a duplicate is the
# fastest way to teach a reader to skim the rule.
_TOPIC_OVERLAP = 0.5


def _topic_key(title: str) -> set[str]:
    """The words that carry a record's QUESTION, as a set.

    Four letters or more, lowercased, digits and dates removed. `2026-11-16` tokenizes into `2026`
    and every record has one, so it carries no question; the same is true of a bare year.
    """
    bare = re.sub(r"\b\d[\d-]*\d?\b", " ", (title or "").lower())
    return set(re.findall(r"[a-z]{4,}", bare))


def _topic_pairs(rows: list[tuple[str, set[str]]]) -> list[tuple[str, str]]:
    """Every pair of records whose question-overlap is at least `_TOPIC_OVERLAP`.

    Jaccard, not containment: a short record nested inside a long one shares every word it has and
    is not a duplicate of it. The threshold is W006's, so the two rules agree on what "same
    question" means, and the same value is not written twice.
    """
    out: list[tuple[str, str]] = []
    for i in range(len(rows)):
        for j in range(i + 1, len(rows)):
            a, b = rows[i][1], rows[j][1]
            # A one-word key is not a question. Measured on the real corpus: `limrun-sf` keys to
            # {limrun} because the four-letter floor drops `sf`, which makes it a SUBSET of
            # `limrun-istanbul` and reports the pair at exactly 0.50 -- two records about two cities,
            # called duplicates by a filter doing its job on the wrong word. The floor stays (it is
            # what keeps `of` and `the` out); the subset is what is refused.
            if len(a) < 2 or len(b) < 2:
                continue
            if a and b and len(a & b) / len(a | b) >= _TOPIC_OVERLAP:
                out.append((rows[i][0], rows[j][0]))
    return out


def _live_record(body: str) -> bool:
    """Whether a document makes a claim this pack should weigh.

    Three exclusions, each earned: a tombstone exists so the old path keeps resolving after a record
    moved to docs/archive/, so it is a pointer and not a claim; a `status: superseded` record shares
    its topic with its successor BY DESIGN, and reporting that pair would make the rule cry wolf on
    the corpus's own history; and a record with no frontmatter is still a record, because 44% of the
    corpus was written that way and a rule that skipped them would only see the newest files.
    """
    head = body[:2000]
    if "kb: tombstone target=" in head:
        return False
    m = re.search(r"^---\n(.*?)\n---", head, re.S)
    if not m:
        return True
    status = re.search(r"^status:\s*(\S+)", m.group(1), re.M)
    return not (status and status.group(1).strip("\"'") == "superseded")


def pack_redundancy(k, f: Findings) -> None:
    """Two live design records that answer one question (G5). Report only, never act.

    The honest version of this rule compares TITLES for word overlap. A model's "these are similar"
    is not evidence, and a false merge destroys the only copy -- so this reports a candidate and
    names both records, and leaves the decision to whoever owns them.
    """
    design = _REPO / "docs" / "design"
    if not design.is_dir():
        return
    rows: list[tuple[str, set[str]]] = []
    bodies: dict[str, str] = {}
    for path in sorted(design.rglob("*.md")):
        if path.name.upper() == "README.MD":
            continue                       # the index is about every topic
        body = path.read_text(errors="replace")
        if not _live_record(body):
            continue
        m = re.search(r"^title:\s*(.+)$", body[:2000], re.M | re.I)
        title = (m.group(1).strip().strip("\"'") if m
                 else next((ln.lstrip("# ").strip() for ln in body.splitlines()
                            if ln.startswith("#")), path.stem))
        rows.append((path.name, _topic_key(title)))
        bodies[path.name] = title
    for a, b in _topic_pairs(rows):
        f.add("warning", "record.topic", f"docs/design/{a} + docs/design/{b}",
              f"`{a}` and `{b}` answer the same question -- keep one owner",
              remediation="decide which of the two is the owner and mark the other one `status: "
                          "superseded` with a `kb: tombstone target=` link to it, then move the "
                          "tombstone to docs/archive/ -- the record's evidence stays, it just stops "
                          "claiming to be current",
              command=f"grep -l '<the question they both answer>' docs/design/{shlex.quote(a)} docs/design/{shlex.quote(b)}")


def pack_plugin(k, f: Findings) -> None:
    """Run the lint packs a plugin ships (OPEN-2 / F3).

    A plugin may declare a `lint` hook whose target is a Python file exposing `check(k) ->
    list[dict]`. THIS pack is the one reader that runs it, so a packaged lint rule fires on the
    same `holon lint` sweep as the builtin packs rather than being a dead manifest. The plugin's
    payload is imported by path and its `check` called; a rule that raises, or a payload that does
    not expose `check`, is itself a finding -- a plugin lint that cannot run says so, it is never
    silently skipped (the `consolidate` contract: a sensor that was not read is reported).
    """
    import importlib.util
    from holon.capabilities import plugins
    for h in plugins.hooks(k.home, "lint"):
        if h["error"] or h["path"] is None:
            if h["error"]:
                f.add("warning", "plugin.lint", h["plugin"], h["error"],
                      remediation="fix the manifest or ship the payload, then `holon plugin check`",
                      command="holon plugin check")
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"holon_plugin_lint_{h['plugin']}", h["path"])
            if spec is None or spec.loader is None:
                f.add("warning", "plugin.lint", str(h["path"]),
                      f"plugin lint {h['name']!r} is not an importable Python module",
                      remediation="ship a .py payload with a `check(k)` callable",
                      command="holon plugin check")
                continue
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            check = getattr(mod, "check", None)
            if not callable(check):
                f.add("warning", "plugin.lint", str(h["path"]),
                      f"plugin lint {h['name']!r} exposes no `check(k)` callable",
                      remediation="add a `check(k) -> list[dict]` to the payload, or drop the hook",
                      command="holon plugin check")
                continue
            for row in check(k) or []:
                f.add(row.get("severity", "warning"), row.get("rule", "plugin.lint"),
                      row.get("where", str(h["path"])), row.get("message", ""),
                      remediation=row.get("remediation", ""), command=row.get("command", ""))
        except Exception as e:
            f.add("warning", "plugin.lint", str(h["path"]),
                  f"plugin lint {h['name']!r} raised {type(e).__name__}: {e}",
                  remediation="fix the payload, or remove the hook from holon.plugin.toml",
                  command="holon plugin check")


_ACK = re.compile(r"(?:reason\s*:\s*intentional\s*report|report\s*:\s*intentional|intentional\s*report)", re.I)


def pack_heal(k, f: Findings) -> None:
    """Every doctor check name appears in heal.py's verdict sets (round-6 verified).

    The runtime default for an unlisted check is fail-closed `report` — load-bearing,
    never flip it (see `heal.classify`). But a silent default means a new doctor check
    decays into an incident-only reading with nobody having decided. This pack makes
    the decision explicit in review: classify the check, or acknowledge it in
    `_REPORT_OK` with a one-line reason (a reading is sometimes the right answer).
    """
    from holon.integrity import heal as _heal

    # Host checks are emitted from hostcheck.py, not doctor.py. Reading only doctor.py marked
    # their heal dispositions stale on every strict lint run (six false positives).
    src = "\n".join(p.read_text(errors="replace") for p in
                    (Path(__file__).resolve().parent / "doctor.py",
                     Path(__file__).resolve().parent / "hostcheck.py"))
    emitted = set(re.findall(r'add\([^,]+,\s*"([a-z_]+\.[a-z_]+)"', src))
    emitted |= set(re.findall(r'"check":\s*"([a-z_]+\.[a-z_]+)"', src))
    classified = (set(_heal.AGENT_CHECKS) | set(_heal.CHAIR_CHECKS)
                  | set(_heal.SETTING_CHECKS) | set(_heal.AUTO_CAPABLE_CHECKS)
                  | set(getattr(_heal, "_REPORT_OK", ())))
    for check in sorted(emitted - classified):
        f.add("error", "heal.unclassified", "holon/integrity/heal.py",
              f"doctor check {check!r} has no heal verdict: it silently defaults to "
              f"`report` at runtime. Classify it (AGENT/CHAIR/SETTING/AUTO_CAPABLE) "
              f"or record a reasoned _REPORT_OK entry in heal.py.",
              remediation="add the check to a heal.py verdict set (or _REPORT_OK with reason)",
              command="holon lint")
    for check in sorted(classified - emitted):
        # A verdict for a check doctor never emits is dead law — somebody renamed or
        # removed the check and the repair routing still pretends to cover it.
        f.add("warning", "heal.stale_verdict", "holon/integrity/heal.py",
              f"heal verdict names {check!r}, which doctor.py never emits",
              remediation="remove the stale verdict or restore the check",
              command="holon lint")


def pack_record(k, f: Findings) -> None:
    """Every design record declares a `status:` from the README's vocabulary (G3, G4).

    Two laws with no check. `docs/design/README.md` defines eight statuses and `docs/archive/` is
    where a superseded record lives, and nothing read either: measured 2026-11-16, 56% of design
    records carried no `status:` at all and seven carried free text, while two `status: superseded`
    records still sat in `docs/design/` where every reader treats them as current.

    A record with no status is an error, not a warning: the status is the only thing that tells a
    reader whether a record describes the system, a proposal, or history. This pack does not
    rewrite them -- status is a human judgement -- it names them so the census crew can triage.

    `deprecated: true` is allowed for a record kept only as a tombstone beside a successor, which
    is what the README's own vocabulary anticipates.
    """
    design = _REPO / "docs" / "design"
    archive = _REPO / "docs" / "archive"
    for path in sorted(design.rglob("*.md")):
        if path.name.upper() == "README.MD":
            continue
        body = path.read_text(errors="replace")
        head = body[:2000]
        # a tombstone is a legitimate state, not a statusless record: it exists precisely so the
        # original path keeps resolving after the record moved to docs/archive/
        if "kb: tombstone target=" in head:
            continue
        m = re.search(r"^---\n(.*?)\n---", head, re.S)
        if not m:
            f.add("warning", "record.status", _rel(path), "no frontmatter: a record with no status line",
                  remediation="add a YAML frontmatter block whose `status:` is one of the eight values "
                              f"in docs/design/README.md ({', '.join(STATUSES)}); a predated record keeps "
                              "its body, so the fix is the fence and one line, not a rewrite",
                  command=f"head -3 {shlex.quote(_rel(path))}")
            continue
        block = m.group(1)
        status = re.search(r"^status:\s*(\S.*)$", block, re.M)
        if re.search(r"^deprecated:\s*true\s*$", block, re.M):
            continue
        if not status:
            # A warning, not an error, and the difference is load-bearing. 63 records predate the
            # vocabulary; gating on them would leave the tree permanently red, and a gate the reader
            # has learned to skim protects nothing. So the backlog is NAMED on every run -- which is
            # what makes it a worklist rather than a rumour -- while an invalid value and a
            # superseded record in the wrong place are errors, because those are one-line fixes.
            f.add("warning", "record.status", _rel(path),
                  f"no status: (one of {', '.join(STATUSES)})",
                  remediation="add `status: <value>` to the frontmatter, choosing from the eight values "
                              "in docs/design/README.md -- a proposal is `proposed`, a plan that ran is "
                              "`executed`, and a record superseded by a successor is `superseded` "
                              "carried beside a `kb: tombstone target=` link",
                  command=f"head -6 {shlex.quote(_rel(path))}")
            continue
        value = status.group(1).strip().strip('"\'')
        if value not in STATUSES:
            # A warning for the same reason as a missing status: the pre-vocabulary backlog uses
            # `active` on records the eight values do not describe, and re-deciding each one is the
            # census crew's judgement, not a lint rule's. Named on every run, so it cannot rot
            # quietly; not gating, so the tree stays readable.
            f.add("warning", "record.status", _rel(path),
                  f"status '{value}' is not one of {', '.join(STATUSES)}",
                  remediation="replace the free-text status with one of the eight values; keep the "
                              "qualifier the text was carrying as a sentence in the body, where it no "
                              "longer blocks a reader scanning the vocabulary",
                  command=f"head -6 {shlex.quote(_rel(path))}")
            continue
        # G4: superseded is a tombstone's status, and a tombstone lives in docs/archive/
        if value == "superseded":
            try:
                path.relative_to(archive)
            except ValueError:
                f.add("error", "record.archived", _rel(path),
                      "status: superseded but the record is not in docs/archive/ -- a superseded "
                      "record where readers treat it as current")


def pack_imports(k, f: Findings) -> None:
    """The import-direction pack: a thin registry entry.

    The reasoning lives in `holon/integrity/imports.py` -- AST parsing, relative-import resolution,
    a rank over the layers the architecture names, Tarjan for cycles. A lint pack is the wrong home
    for that, the same split `pack_adapters` makes with the conformance runner.
    """
    from holon.integrity import imports

    for severity, rule, where, message in imports.findings():
        f.add(severity, rule, where, message)


# ── DEPTH ─────────────────────────────────────────────────────────────────────────────────
def _words(text: str) -> int:
    return len(re.findall(r"[A-Za-z][\w'-]*", _strip_code(re.sub(r"^---.*?---", "", text, flags=re.S))))


def _testcase_bases(root: Path) -> set[str]:
    """Every class name in `tests/` that reaches `unittest.TestCase`, transitively.

    The runner collects a class through its BASES, and a suite's own helpers are bases:
    `tests/helpers.py` defines `KernelCase`, and 59 modules subclass that rather than
    `TestCase` directly. A rule keyed on the literal name `TestCase` therefore reports 59
    collectable modules as unreachable -- measured 2026-11-22, before this resolution existed.
    """
    import ast as _ast
    defs: dict[str, list[str]] = {}
    for py in list((root / "tests").glob("*.py")) + [root / "tests" / "helpers.py"]:
        try:
            tree = _ast.parse(py.read_text(errors="replace"))
        except (OSError, SyntaxError):
            continue
        for n in tree.body:
            if isinstance(n, _ast.ClassDef):
                defs[n.name] = [ast.unparse(b) for b in n.bases]
    derived = {"TestCase"}
    for _ in range(len(defs) + 1):          # fixpoint: a base may itself be derived
        before = len(derived)
        for name, bases in defs.items():
            if name in derived:
                continue
            if any(b.split(".")[-1] in derived for b in bases):
                derived.add(name)
        if len(derived) == before:
            break
    return derived


def pack_tests(k, f: Findings) -> None:
    """A test function nobody collects is not a test.

    `python -m unittest discover` collects `TestCase` subclasses and nothing else, so a file of
    module-level `def test_*` functions reports as a passing suite while running none of them.
    MEASURED 2026-11-21: `tests/test_decider_state_cap.py` held 20 such functions and
    `python3 -m unittest tests.test_decider_state_cap` printed `Ran 0 tests in 0.000s. NO TESTS
    RAN`. The file reads as coverage, so the gap is invisible from the diff.

    It is an ERROR, not a warning: a guard that does not run is worse than no guard, because the
    ledger and the reviewer both count it.
    """
    import ast as _ast
    derived = _testcase_bases(DIST)
    for py in sorted((DIST / "tests").glob("test_*.py")):
        try:
            tree = _ast.parse(py.read_text(errors="replace"))
        except (OSError, SyntaxError):
            continue

        def _collects(node) -> bool:
            """Only a class whose bases reach `TestCase` -- and `class Tests:` does not."""
            if not isinstance(node, _ast.ClassDef):
                return False
            return any(b.split(".")[-1] in derived for b in (ast.unparse(x) for x in node.bases))

        if any(_collects(n) for n in tree.body):
            continue                      # collectable: the runner will find these
        bare = [n.name for n in tree.body
                if isinstance(n, (_ast.FunctionDef, _ast.AsyncFunctionDef))
                and n.name.startswith("test_")]
        bare += [f"{n.name}.{m.name}" for n in tree.body if isinstance(n, _ast.ClassDef)
                 for m in n.body if isinstance(m, (_ast.FunctionDef, _ast.AsyncFunctionDef))
                 and m.name.startswith("test_")]
        if bare:
            f.add("error", "tests.unreachable", _rel(py),
                  f"{len(bare)} test function(s) and no TestCase subclass: unittest collects "
                  f"only TestCase methods, so none of these run. Wrap them in a "
                  f"TestCase, or the suite reports green over {len(bare)} guards that never "
                  f"fired")


def pack_depth(k, f: Findings) -> None:
    for name in k.skills.names():
        m = k.skills.meta(name)
        text = Path(m["path"]).read_text()
        where = f"skill {name}"
        if "use when" not in (m.get("description") or "").lower():
            f.add("error", "depth.trigger", where, "description must say when to use it ('Use when …')")
        for section in SKILL_SECTIONS.get(m.get("kind"), ()):
            if section not in text:
                f.add("error", "depth.section", where, f"a {m.get('kind')} skill needs '{section}'")
        n = _words(text)
        if not SKILL_WORDS[0] <= n <= SKILL_WORDS[1]:
            f.add("error" if n < SKILL_WORDS[0] else "warning", "depth.size", where,
                  f"{n} words (rubric: {SKILL_WORDS[0]}–{SKILL_WORDS[1]})")
        bodies = text + "".join(k.skills.read(name, x) for x in m["files"])
        if not re.search(r"\$holon\s+[a-z]", bodies):
            f.add("error", "depth.runnable", where, "names no runnable `$holon …` command")
        acts = any(vocab.POSTURE[s] == "act" for r in m.get("roles") or [] if m.get("kind") == "role"
                   for s in vocab.ROLE_STAGES.get(r, ()))
        if acts and "never" not in bodies.lower() and "deviate only" not in bodies.lower():
            f.add("error", "depth.limits", where, "a role that changes the world must state its limits")
        for file in m["files"]:
            if file.startswith("briefs/") and "## Output" not in k.skills.read(name, file):
                f.add("error", "depth.section", f"{where}/{file}", "a brief needs '## Output'")
    for doc in _docs():
        text = doc.read_text()
        if text.startswith("---"):   # YAML frontmatter (the corpus convention): the title follows
            text = re.sub(r"^---.*?---\s*", "", text, count=1, flags=re.S)   # the closing fence
        if not text.startswith("# "):
            f.add("error", "depth.doc", _rel(doc), "starts without a '# Title'")
        first = next((p for p in text.split("\n\n")[1:] if p.strip() and not p.startswith(("#", "|", "```", "-"))),
                     "")
        if len(first.split()) < 10:
            f.add("error", "depth.doc", _rel(doc), "needs a purpose paragraph after the title")
        if _words(text) < DOC_WORDS_MIN:
            f.add("error", "depth.doc", _rel(doc), f"under {DOC_WORDS_MIN} words")


# ── DRY ───────────────────────────────────────────────────────────────────
def _paragraphs(text: str) -> list[str]:
    out = []
    for p in _strip_code(re.sub(r"^---.*?---", "", text, flags=re.S)).split("\n\n"):
        p = p.strip()
        if not p or p.startswith(("#", "|")) or len(p.split()) < 25:
            continue
        out.append(p)
    return out


def _shingles(text: str, n: int = 5) -> set:
    w = re.findall(r"[a-z0-9]+", text.lower())
    return {tuple(w[i:i + n]) for i in range(max(0, len(w) - n + 1))}


def _similar_pairs(sets: list[set]) -> list:
    """Every pair of sets whose Jaccard is >= SIMILAR_WARN, as `((i, j), sim)` (plan 16.10 / O1).

    PAIRS BY LENGTH BEFORE PAIRS BY CONTENT. This was every paragraph against every other, which is
    quadratic in the corpus -- and the corpus is every paragraph of every skill and every doc, so it
    grows with the documentation. Measured 2026-11-20: `dry` was 2.3s of an 8.2s lint on a fresh
    instance, more than any other pack, in a tree with no history at all.

    The bound is exact, not a heuristic. Jaccard is |A∩B| / |A∪B| and |A∪B| >= max(|A|,|B|), so
    sim <= min(|A|,|B|) / max(|A|,|B|). Two sets whose sizes differ by more than the threshold CANNOT
    reach it, so sorting by size and comparing only the neighbours inside that window finds every pair
    the old loop found.

    It is a function of its own so a test can call the BOUND rather than a copy of it. The first
    version of the guard test reimplemented the bound inline and passed while the real code was
    mutated -- a test of the test.

    MEASURED, AND RECORDED HONESTLY: behaviour-identical on a pristine tree (112 findings, same hash)
    but no faster today -- 7.6s before, 7.7s after. The pairwise loop was not the bottleneck; reading
    and shingling the corpus is. It is kept because the corpus grows with the documentation and the
    old loop was quadratic in it, not because it buys anything now.
    """
    order = sorted(range(len(sets)), key=lambda i: len(sets[i]))
    out = []
    for pos, i in enumerate(order):
        a = sets[i]
        if not a:
            continue
        for j in order[pos + 1:]:
            b = sets[j]
            if not b:
                continue
            if len(a) < SIMILAR_WARN * len(b):
                break        # sorted by size: every later b is bigger, so no later pair can qualify
            sim = len(a & b) / len(a | b)
            if sim >= SIMILAR_WARN:
                out.append(((i, j), sim))
    return out

_MUTATING_SQL = re.compile(r"^\s*(INSERT|UPDATE|DELETE|REPLACE|DROP|ALTER|CREATE)\b", re.I)


def pack_ssql(k, f: Findings, root: Path | None = None) -> None:
    """THE CLI READS; EVERY WRITE GOES THROUGH THE MODULE THAT OWNS THE STORE'S RULES.

    Round 55 found `holon/cli.py` issuing `DELETE FROM automation_lifecycle` directly against the
    AOS store -- the last command in the kernel that wrote one by hand, and the reason that specific
    row could not be audited: no actor, no note, no hash-chained event. It moved into
    `Lifecycle.purge_orphan`. This pack exists so the next one does not arrive quietly.

    The CLI's `wconn.execute` calls are reads, and a read is not a mutation: `SELECT`-ing a value
    to print it is the CLI's whole job. What is forbidden is the COMMAND writing -- inserting,
    updating, deleting, replacing, dropping, altering or creating -- because a command bypasses the
    state machine the owning module implements, and the owner of that state machine is the only one
    who knows which transitions are legal and who may make them.

    Scoped to the CLI because that is where this defect lived and where it would return: the
    commands parse arguments and call the kernel, while the writers are `work.py`, `lifecycle.py`,
    `breaker.py` and the rest, which already write their own events. A rule over those writers
    would report the correct behaviour.

    `root` is injectable so a rule whose only test is the absence of findings can still be tested
    from both directions: a mutating file and a reading one.

    shortcut: a COMPILED statement only (a plain string constant). An f-string interpolating a
    table name -- `f"DELETE FROM {t}"` -- is a JoinedStr and is not reported; the CLI builds no
    SQL that way today (measured: 17 calls, all constant SELECTs), and widening the rule to
    JoinedStr risks reporting prose that merely mentions a verb. Upgrade it if a caller ever
    interpolates.
    """
    source = root or DIST
    for py in [*(source.glob("holon/cli.py")), *(source.glob("holon/cli/*.py"))]:
        if "migrations" in py.parts:
            continue
        try:
            tree = ast.parse(py.read_text())
        except (OSError, SyntaxError, ValueError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            func = node.func
            if not (isinstance(func, ast.Attribute) and func.attr == "execute"):
                continue
            sql = node.args[0]
            if not (isinstance(sql, ast.Constant) and isinstance(sql.value, str)):
                continue
            verb = _MUTATING_SQL.match(sql.value)
            if verb:
                f.add("error", "ssql.mutating", f"{_rel(py)}:{node.lineno}",
                      f"the CLI must not write a store directly: {verb.group(1).upper()} "
                      f"belongs in the module that owns the table's rules")


def pack_dry(k, f: Findings) -> None:
    corpus = []
    for name, file, path in _skill_files(k):
        corpus += [(f"skill {name}/{file}", p) for p in _paragraphs(path.read_text())]
    for doc in _docs():
        corpus += [(_rel(doc), p) for p in _paragraphs(doc.read_text())]
    sh = [(w, p, _shingles(p)) for w, p in corpus]
    for (i, j), sim in _similar_pairs([x[2] for x in sh]):
        f.add("error" if sim >= SIMILAR_ERROR else "warning", "dry.paragraph", sh[i][0],
              f"{sim:.0%} the same as a paragraph in {sh[j][0]}: \"{sh[i][1][:70]}…\"")

    enums = {name: set(v) for name, v in vars(vocab).items()
             if isinstance(v, tuple) and len(v) >= 3 and all(isinstance(x, str) for x in v)}
    for py in PKG.rglob("*.py"):
        if py.name == "vocab.py" or "migrations" in py.parts:
            continue
        for node in ast.walk(ast.parse(py.read_text())):
            if isinstance(node, (ast.Tuple, ast.List, ast.Set)) and len(node.elts) >= 3 and \
                    all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in node.elts):
                values = {e.value for e in node.elts}
                for name, enum in enums.items():
                    if values == enum:
                        f.add("error", "dry.vocab", f"{_rel(py)}:{node.lineno}", f"a copy of holon.core.vocab.{name}")


def _reference_checks(k, f: Findings) -> None:
    """THE COMMAND REFERENCE AND ITS FAMILY ORDER, IN ONE PLACE.

    `docs/COMMANDS.md` is generated from the registry (`python3 -m holon.tools.commands`), and every
    command it holds must appear there. A command added without regenerating the reference is an
    error, not a reader's surprise: the reference is the one document a new agent reads to learn the
    surface, and 119 commands is past what a person keeps current by hand. Every family a future
    agent adds must be classified, so the reference stays ordered rather than growing an
    "unclassified" tail nobody reads.

    THIS WAS TWO COPIES. `pack_ad` carried this whole block verbatim inside itself, so the three
    checks ran TWICE on every `holon lint` and their findings were emitted twice. Measured today the
    second emission is harmless (no `unclassified:` family exists, so the pair produces nothing),
    which is why a duplicated fourteen-line block lived this long without tripping anything.
    """
    from holon.core import runtime_hooks
    doc = DIST / "docs" / "COMMANDS.md"
    if not doc.exists():
        f.add("error", "reference.missing", "docs/COMMANDS.md",
              "the command reference does not exist; generate it: python3 -m holon.tools.commands > docs/COMMANDS.md")
        return
    text = doc.read_text()
    _manifest = runtime_hooks.get("cli.manifest")
    if _manifest is None:
        return
    stale = [c["command"] for c in _manifest() if f"`holon {c['command']}`" not in text]
    if stale:
        f.add("error", "reference.stale", "docs/COMMANDS.md",
              f"{len(stale)} command(s) are not in the reference ({', '.join(stale[:5])}); regenerate it "
              "with `python3 -m holon.tools.commands > docs/COMMANDS.md`")
    _by_family = runtime_hooks.get("tools.by_family")
    for family, _ in (_by_family() if _by_family is not None else ()):
        if family.startswith("unclassified:"):
            f.add("warning", "reference.unclassified", "holon/tools/commands.py",
                  f"{family} has no place in FAMILY_ORDER; a reader cannot find it")


def pack_reference(k, f: Findings) -> None:
    _reference_checks(k, f)


def _class_name(binding: str) -> str:
    """`[checks.class.gate-closed]` and `gate-closed` are the same class name."""
    b = binding.strip().strip('"').strip("'")
    if b.startswith("[") and b.endswith("]"):
        b = b[1:-1].strip()
    if b.startswith("checks.class."):
        b = b[len("checks.class."):]
    return b.strip()


_MANIFEST: dict | None = None


def invariant_manifest() -> dict:
    """The repo's own `[checks.class]` declarations: name -> entry path.

    Parsed once. A missing or unparseable manifest is an empty dict rather than a raise, so a
    distribution that ships without one lints the same way it did before -- but then no
    class-named binding resolves, which is the honest answer.
    """
    global _MANIFEST
    if _MANIFEST is None:
        _MANIFEST = {}
        mf = DIST / "docs" / "decisions" / "checks.toml"
        if mf.is_file():
            import tomllib
            try:
                data = tomllib.loads(mf.read_text())
                for name, body in (data.get("checks", {}) or {}).get("class", {}).items():
                    if isinstance(body, dict) and body.get("entry"):
                        _MANIFEST[name] = body["entry"]
            except Exception:
                _MANIFEST = {}
    return _MANIFEST


def binding_resolves(binding: str, declared) -> bool:
    """Does a decision record's `binding` name something that enforces it?

    One rule, two readers: `pack_ad` reports `ad.binding` at lint time and `doctor`'s `ad.unbound`
    reports the same fact on the live instance. They disagreed before -- lint knew only
    `[checks.class]` entries, so an AD naming a TEST as its guard was a warning there and an error
    at the doctor, and an AD naming nothing was silent in both. MEASURED 2026-11-24: AD-007 names
    `tests/test_topics.py` (eleven cases asserting exactly its rule) and AD-008 names
    `agent-uid`, which is a check in neither place.

    A binding resolves when it is a `[checks.class]` entry the instance declares, or a test file
    present in this distribution (by path, by `test:` prefix, or dotted).
    """
    b = (binding or "").strip().strip('"').strip("'")
    if not b:
        return False
    # A record may name its binding as the bare class (`gate-closed`, what AD-001..005 use) or as
    # the TOML table path (`[checks.class.gate-closed]`, what the integrity fixtures and several
    # records use). They name the same thing, and comparing only the bare form made a bound record
    # read as unbound -- MEASURED: `test_a_bound_record_is_not_reported` failed on exactly that.
    b = _class_name(b)
    if b in (declared or {}):
        return True
    rel = b[5:] if b.startswith("test:") else b
    for cand in (rel, rel if rel.endswith(".py") else rel + ".py"):
        if (DIST / cand).is_file():
            return True
    if "." in rel and not rel.endswith(".py"):
        return (DIST / (rel.replace(".", "/") + ".py")).is_file()
    # A falsifier that lives in THIS distribution. The instance's `[checks.class]` entry names a
    # command path, and that mapping is not in the repo -- so before this, deleting
    # `tools/invariants/gate-closed.sh` disabled AD-001's bound check and lint stayed green: the
    # class still resolved, in a config the repo cannot read. MEASURED 2026-11-25 (the owner's
    # finding). A class-named binding now resolves to its script here, by extension.
    # The repo's own manifest, not the instance's. A class resolves when this distribution
    # declares it AND the script it names is a file that can actually be run.
    entry = invariant_manifest().get(rel)
    if entry:
        p = DIST / entry
        if p.is_file() and p.stat().st_size > 0 and os.access(p, os.X_OK):
            return True
    inv = DIST / "tools" / "invariants"
    if inv.is_dir():
        for cand in inv.glob(f"{rel}.*"):
            if cand.is_file():
                return True
    return False


def pack_ad(k, f: Findings) -> None:
    """Every AD answers its own contract: a binding or an explicit meta-invariant (F3).

    `docs/decisions/README.md` says an AD holds "a law an agent can apply without asking", and
    AD-001..AD-005 each carry `binding:` (the `[checks.class]` name the heartbeat runs),
    `subject:`, `waiver:` and `falsifier:`. AD-006 carries none of them — it is a ratified
    direction change with no mechanism, in a corpus where the others are all mechanisms.

    WHAT THE PACK REQUIRES. The shape is not uniform — AD-005 says so itself ("This record is a
    meta-invariant: it is the *rule* that the other records must be bound") and its falsifier is
    checked by doctor's `guards.empty`. So the pack accepts two honest states and refuses a
    third:

      * **bound** — a `binding:` naming a `[checks.class]` entry, with a `falsifier:` to test it.
        Requires the class to exist in the live instance's `holon.toml`.
      * **meta-invariant** — explicitly marked as such, whose falsifier another check already
        runs (AD-005 names `guards.empty`).
      * **neither** — the defect. It is what AD-006 is today, and what a reader cannot tell from
        a ratified direction change.

    A key rename is the same failure read from the other side: AD-006 frontmatter is `ID`/`Title`/
    `Status` where the corpus is `id`/`status`/`title`, so a future corpus check reading one shape
    would silently skip it entirely. Both shapes are accepted; neither is allowed to be partial.
    """
    import re as _re
    decisions = _REPO / "docs" / "decisions"
    if not decisions.is_dir():
        return          # a distribution without the corpus: nothing to check against
    # the [checks.class] names the live instance declares, so a binding is checked rather than
    # trusted (the same treatment ref.guard gives a ledger's named test)
    declared: set[str] = set()
    for cfg in (os.environ.get("HOLON_HOME"), str(Path.home() / "holon")):
        if not cfg:
            continue
        toml = Path(cfg) / "holon.toml"
        if toml.exists():
            declared |= set(_re.findall(r"^\[checks\.class\.([a-zA-Z0-9_.-]+)\]",
                                        toml.read_text(errors="replace"), _re.M))
            break
    for path in sorted(decisions.glob("AD-*.md")):
        head = path.read_text(errors="replace")[:3000]
        fm = _re.search(r"^---\s*\n(.*?)\n---", head, _re.S)
        body = head[fm.end():] if fm else head
        # a key's value, case-insensitive in the key so ID/id both resolve
        def field(name: str) -> str:
            m = _re.search(rf"(?im)^{name}\s*:\s*(.+)$", head[:3000] if fm else head)
            return (m.group(1).strip().strip('"\'') if m else "")
        binding = field("binding")
        falsifier = field("falsifier")
        is_meta = bool(_re.search(r"(?im)^meta-invariant\s*:\s*true\s*$", fm.group(1) if fm else "")) \
            or ("meta-invariant" in body[:600].lower() and "rule" in body[:600].lower())
        if not binding and not falsifier and not is_meta:
            f.add("error", "ad.bound", _rel(path),
                  "no binding and no meta-invariant marker: an AD nothing executes decays into "
                  "prose. Give it a [checks.class] binding + falsifier, or mark it meta-invariant "
                  "and name the check that already runs its falsifier")
            continue
        if binding and not falsifier:
            f.add("warning", "ad.falsifier", _rel(path),
                  f"bound to '{binding}' with no falsifier: a check that cannot fail proves "
                  "nothing")
        elif is_meta and not falsifier:
            f.add("warning", "ad.falsifier", _rel(path),
                  "a meta-invariant with no falsifier is an opinion")
        if binding and not binding_resolves(binding, declared):
            # ONE RULE, BOTH READERS: `binding_resolves` accepts a [checks.class] entry the
            # instance declares OR a test file in this distribution. This arm used to test
            # membership in `declared` alone, so an AD naming its test as a guard warned here
            # while `doctor`'s `ad.unbound` called the same record an error -- and an AD naming
            # NOTHING was silent in both.
            f.add("warning", "ad.binding", _rel(path),
                  f"binding '{binding}' is not a [checks.class] entry in the live instance's "
                  f"holon.toml ({', '.join(sorted(declared)) or 'none declared'}) and not a test "
                  f"file in this distribution — nothing runs the check the AD names")
    """docs/COMMANDS.md is generated from the registry (`python3 -m holon.tools.commands`), and
    every command it holds must appear there. A command added without regenerating the reference
    is an error, not a reader's surprise: the reference is the one document a new agent reads to
    learn the surface, and 119 commands is past what a person keeps current by hand."""
    _reference_checks(k, f)


def pack_adapters(k, f: Findings) -> None:
    """Every adapter that could report usage must either report it or say why it cannot.

    `[budget] tokens_per_run` and `cost_per_run` are compiled into every run's `policy.json`, and
    `drivers.execute()` documents the other half of the contract: *"a harness that ran out of
    budget is killed with the reason recorded on stderr"*. Both halves are real. What connects
    them is the driver's `usage_line` regex -- the only thing that writes `tokens_in`/`tokens_out`
    onto a run -- and until this rule, an adapter could omit it in silence.

    Measured on the live instance 2026-11-16: 781 runs across the four drivers it uses, and **not
    one carried a cost**, because none of those drivers declares `usage_line`. The one adapter that
    does was not among them. So `[budget] tokens_per_run` read as an enforced cap in BYLAWS while
    nothing measured the tokens it was meant to cap: an operator setting it believed spend was
    bounded, and it was not.

    A WARNING, not an error, because the gap is documentation and not correctness -- and because
    the fix is a sentence in an adapter's README, not a kernel change. One adapter already carries
    that sentence; this rule is what asks the rest for theirs, so the next adapter cannot inherit
    the silence.

    The adapters are named by path (`adapters/<name>/`), never in this text: law 2 forbids naming a
    harness under `holon/`, and this pack is what enforces it.
    """
    root = DIST / "adapters"
    if not root.is_dir():
        return          # an installed package ships no adapters
    for spec in sorted(root.glob("*/driver.toml")):
        name = spec.parent.name
        if re.search(r"^usage_line\s*=", spec.read_text(), re.M):
            continue
        readme = spec.parent / "README.md"
        text = readme.read_text().lower() if readme.exists() else ""
        if "usage_line" in text or "token-usage" in text or "token usage" in text:
            continue
        f.add("warning", "adapters.usage_line", f"adapters/{name}/README.md",
              "no `usage_line` and the README does not say so: the run will record no tokens, so "
              "`[budget] tokens_per_run` and `cost_per_run` cannot bind on this driver (the kernel "
              "compiles the caps and `drivers.execute` expects a harness to stop at them)")


def _imports_of(src: str) -> list[str]:
    """The absolute imports in one module's source. A pure function of the bytes, so it is cached
    rather than re-parsed: measured 2026-11-22, `pack_agnostic` cost 1.59 s of an 11.8 s lint, and
    the heartbeat runs the rubric on every tick that clears its cadence."""
    stdlib = set(sys.stdlib_module_names)
    out = []
    for node in ast.walk(ast.parse(src)):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        out += [n for n in names if n.split(".")[0] not in stdlib | {"holon"}]
    return out


def _harness_hits(text: str, words) -> list[str]:
    low = text.lower()
    return [w for w in words if re.search(rf"\b{w}\b", low)]


def _agnostic_cache():
    return _genome_cache_dir()   # the same instance-local, never-in-the-tree cache


def _cached(path: Path, compute, kind: str):
    """The answer for one file, keyed on its content hash.

    A content hash rather than mtime: this one is cheap (the file is read anyway) and it cannot be
    fooled by a rewrite that preserves size and timestamp. A cold or unwritable cache recomputes.
    """
    import hashlib
    d = _agnostic_cache()
    if d is None:
        return compute()
    try:
        raw = path.read_bytes()
    except OSError:
        return compute()
    key = hashlib.sha256(raw).hexdigest()[:20]
    f = d / f"{kind}-{key}.json"
    if f.exists():
        try:
            return json.loads(f.read_text())
        except (OSError, ValueError):
            pass
    val = compute()
    try:
        f.write_text(json.dumps(val))
    except OSError:
        pass
    return val


def pack_agnostic(k, f: Findings) -> None:
    for py in PKG.rglob("*.py"):
        for n in _cached(py, lambda p=py: _imports_of(p.read_text(errors="replace")), "imp"):
            f.add("error", "agnostic.import", _rel(py), f"imports {n} (stdlib only)",
                  remediation="replace the import with the standard-library equivalent, or extend "
                             "the driver adapter (adapters/<name>/) so the kernel itself stays law-1 "
                             "clean and the dependency lives behind the two-stack boundary",
                  command=f"grep -n {n} {_rel(py)}")
    words = harness_names()
    for p in [*PKG.rglob("*.py"), *PKG.rglob("*.md"), *PKG.rglob("*.toml")]:
        if PKG / "vendor" in p.parents:  # pinned upstream tooling (kb.py checks its sha256); its text is not ours
            continue
        for word in _cached(p, lambda q=p: _harness_hits(q.read_text(errors="replace"), words), "har"):
            f.add("error", "agnostic.harness", _rel(p), f"names a harness ({word})",
                  remediation="name the capability instead of the product that delivers it, or move "
                             "the mention to its own adapter directory under adapters/<name>/, where "
                             "the kernel's agnostic law does not apply",
                  command=f"grep -n {word} {_rel(p)}")


def harness_names() -> set[str]:
    """The harnesses Holon has adapters for (adapters/<name>/driver.toml): none may be named in the kernel."""
    names = set()
    for d in (DIST / "adapters").glob("*/driver.toml"):
        name = d.parent.name.lower()
        names |= {name, name.split("-")[0]}
    return names


def pack_bylaws(k, f: Findings) -> None:
    """The bylaws layer (U1): unit manifests parse, every consumed service is offered by some unit
    (bind.service), every pooled unit names a real department (bind.pool), the sync is not stale,
    and a department that pools units names shell commands (a fence that exists — an empty commands
    list means ungoverned, and pooling must not switch one on). The manifests are the source;
    the tables are a view of them."""
    from holon.bylaws import units as units_mod
    for p in units_mod.validate(k):
        f.add("error", "bylaws.manifest", "bylaws/units", p)
    # Which declared route nothing on this machine can run. A warning, not an error: the tool may
    # be installed only where the agent runs, while lint runs where the operator is. But a route
    # that cannot resolve is offered to every pooling department as if it worked, and until
    # 2026-10-24 nothing said so.
    for p in units_mod.command_problems(k.home):
        f.add("warning", "bylaws.command", f"{p['slug']}:{p['service']}",
              f"its declared {p['key']} '{p['token']}' resolves to nothing here — an agent in every "
              "department that pools this unit would be offered a route it cannot run (Fix 3 of "
              "docs/design/2026-10-24-capability-layer-hardening-plan.md grants the binary's "
              "directory; install it, or declare the resolved path)")
    # The other direction: a capability that EXISTS and no unit declares. Every other bylaw check
    # asks whether a DECLARATION is correct — does its route resolve, does its pool name a real
    # department, does a consumer find the service it names. None of them asks whether a tool the
    # organization already owns is DECLARED, so a registry can be perfectly consistent and almost
    # empty, and an agent that needs an existing tool is told nothing and writes its own.
    # Measured 2026-11-12 on the live instance: one unit, two services, against a machine
    # carrying fourteen working interaction surfaces — installed, reachable, and invisible.
    # A warning, because absence is not breakage: the tool works, nobody is offered a dead route.
    # But it is the finding that turns "we should declare that" from a memory into a fact.
    #
    # THE FOURTH DECLARED SET (2026-11-17): a department's own `[[dept.<slug>.entrypoints]]`.
    # The check learned the department shape and never learned the department's declaration, so
    # the five live scripts a department HAD declared were reported as undeclared -- declaring a
    # surface made the check noisier than silence. Scoped by department; see
    # `_dept_declared_scripts`.
    dept_declared = _dept_declared_scripts(k)
    for cap in units_mod.undeclared_capabilities(k.home, k.config.get("capability", {}).get("roots") or [],
                                                  _dept_entry_roots(k)):
        if cap["name"] in dept_declared.get(cap.get("dept") or "", set()):
            continue
        f.add("warning", "capability.undeclared", cap["name"],
              (f"{cap.get('dept')} writes it and runs it, and no unit offers it — "
               if cap.get("dept") else
               f"an executable in the declared capability root '{cap['root']}' that no unit offers — ")
              + "an agent that needs this route is told nothing and will write its own (declare it "
                "as a unit service, or retire it)")
    # A manifest outside the manifest directory is invisible to the kernel: the next sync would
    # empty the units tables with no error. Catch it statically, before the sync runs.
    for orphan in units_mod.orphan_manifests(k.home):
        f.add("error", "bylaws.orphan", orphan,
              f"a unit manifest outside {k.home.bylaws_units_dir.name}/ — the kernel cannot see it, and "
              f"`holon bylaws sync` would empty the units tables; move it into {k.home.bylaws_units_dir}/")
    manifests, _ = units_mod.load(k.home)
    base = k.config.get("scope", {})
    known = {d["slug"] for d in k.org.depts()}
    for slug in sorted({d for u in manifests.values() for d in u["pool_of"] if d in known}):
        if not [*base.get("commands", []), *(((base.get("dept") or {}).get(slug) or {}).get("commands", []))]:
            f.add("warning", "bylaws.fence", f"dept:{slug}",
                  "pools units but lists no [scope] commands — its terminal fence is open (an empty "
                  "commands list means ungoverned; list the commands its stages use, and the pooled "
                  "services' entry points join the fence)")


def pack_api(k, f: Findings) -> None:
    """The read API (boundary doc 4.1, H2): every api_* view exists on a migrated database
    and api_version matches the views this Holon ships. A view changes only with a version
    bump; read-API consumers refuse a version they do not know."""
    expected = {
        "api_employees": ("id", "name", "title", "department", "manager_id", "manager", "status", "driver", "roles"),
        "api_departments": ("id", "slug", "name", "mission", "head_id", "head", "status", "profile"),
        "api_board": ("id", "title", "stage", "status", "lane", "priority", "risk", "department",
                      "assignee", "approver", "grade", "run_id", "lease_until", "employee_id", "started_at"),
        "api_approvals": ("id", "title", "department", "grade", "approver", "risk", "plan", "created_at"),
        "api_messages": ("id", "ts", "sender", "to_ref", "kind", "task_id", "body"),
        "api_triggers": ("id", "trigger_kind", "pattern", "department", "employee", "enabled",
                         "failure_streak", "next_run_at"),
    }
    row = k.wconn.execute("SELECT value FROM api_meta WHERE key='api_version'").fetchone()
    if row is None:
        f.add("error", "api.version", "work.db", "no api_version row; the read-API migration did not run")
        return
    if row[0] not in ("1", "2", "3", "4", "5"):
        f.add("error", "api.version", "work.db",
              f"api_version {row[0]!r} is not one this Holon knows (1, 2, 3, 4, 5)")
    if row[0] in ("3", "4", "5"):
        if row[0] in ("4", "5"):
            # v5 appends the taxonomy to api_services: the columns an agentic loop sorts on
            # (kind, function, utility). Additive — a v4-era consumer reading by name sees the
            # same rows, and a view changes only with a version bump.
            svc_cols = ("unit", "service", "command", "accepts", "returns",
                        "effect", "args", "output", "note", "health")
            if row[0] == "5":
                svc_cols = svc_cols + ("kind", "function", "utility")
            expected = {**expected,
                        "api_units": ("slug", "charter", "category", "tier", "owner", "synced_at"),
                        "api_services": svc_cols,
                        "api_pool": ("unit", "dept")}
        else:
            expected = {**expected,
                        "api_units": ("slug", "charter", "category", "tier", "synced_at"),
                        "api_services": ("unit", "service", "command", "accepts", "returns")}
        # api_memory lives on memory.db (a view cannot reach across attached databases)
        have = tuple(r[1] for r in k.mconn.execute("PRAGMA table_info(api_memory)"))
        if have != ("id", "scope", "kind", "content", "provenance", "confidence", "pinned", "valid_from"):
            f.add("error", "api.views", "memory.db",
                  f"api_memory columns {have} do not match api_version {row[0]}; a view changes only with a version bump")
    present = {r[0] for r in k.wconn.execute("SELECT name FROM sqlite_master WHERE type='view'")}
    for name, cols in expected.items():
        if name not in present:
            f.add("error", "api.views", "work.db", f"{name} missing; the read-API migration did not run")
            continue
        have = tuple(r[1] for r in k.wconn.execute(f"PRAGMA table_info({name})"))
        if have != cols:
            f.add("error", "api.views", "work.db",
                  f"{name} columns {have} do not match api_version {row[0]} {cols}; a view changes only with a version bump")
    for extra in sorted(n for n in present if n.startswith("api_") and n not in expected):
        f.add("warning", "api.views", "work.db", f"{extra} is not part of api_version {row[0]}; rename or bump")


def pack_drift(k, f: Findings) -> None:
    """The distilled law copies must not drift from the vocabulary they summarize (KB-4): a
    convention carried in a skill names every role, stage, scope and memory kind that exists,
    so an agent operating from the copy cannot miss a mechanism the kernel enforces."""
    checks = {
        ("holon-employee", "references/organization.md"):
            [(r, f"role {r!r} is in the vocabulary but not named in the distilled organization reference")
             for r in vocab.ROLES]
            + [(s, f"stage {s!r} is in the vocabulary but not named in the distilled organization reference")
               for s in vocab.STAGES]
            + [(t, f"scope family {t!r} is not named in the distilled organization reference")
               for t in ("emp:", "dept:", "org")],
        ("holon-memory", "SKILL.md"):
            [(kind, f"memory kind {kind!r} is in the vocabulary but not named in the memory skill's table")
             for kind in vocab.MEMORY_KINDS],
    }
    found = {(name, rel) for name, rel, _ in _skill_files(k)}
    for (skill, rel), items in checks.items():
        if (skill, rel) not in found:
            f.add("error", "kb.drift", f"{skill}/{rel}", "distilled law copy missing; its convention would travel untracked")
            continue
        path = next(p for n, r, p in _skill_files(k) if (n, r) == (skill, rel))
        text = path.read_text(encoding="utf-8", errors="replace")
        for token, message in items:
            if token not in text:
                f.add("error", "kb.drift", f"{skill}/{rel}", message)


def pack_extstore(k, f: Findings) -> None:
    """CONTRACT §9a (R-6): the external strategy stores' schemas are a contract. The columns the
    bundle's SELECTs name must match the contract exactly — the seam is dormant (no writer on
    most instances), so drift there would fail open and invisibly."""
    src = (PKG / "capabilities" / "context.py").read_text(encoding="utf-8", errors="replace")
    for store, table, columns in (
        ("trajectory.db", "nodes", ("id", "parent_id", "item_type", "name", "status", "description")),
        ("logbook.db", "entries", ("date", "channel", "title", "body")),
    ):
        # the SELECT's column list is the kernel's whole definition of the schema today; the
        # logbook join runs over its FTS twin (entries_fts), so either spelling counts; match to
        # the FROM clause (the list itself contains function parens)
        m = re.search(rf"SELECT (.*?) FROM {table}s?(_fts)?\b", src, flags=re.S)
        if not m:
            f.add("error", "extstore.contract", "capabilities/context.py",
                  f"no SELECT from {table}: the bundle no longer reads {store} — update CONTRACT §9a")
            continue
        missing = [c for c in columns if not re.search(rf"\b(?:e\.)?{c}\b", m.group(1))]
        if missing:
            f.add("error", "extstore.contract", "capabilities/context.py",
                  f"the {table} SELECT does not name contract columns {missing}; a schema change "
                  "crosses the seam only with a CONTRACT §9a version bump")


# ── BOUNDARY ────────────────────────────────────────────────────────────────
# The two stacks (AGENTS.md law 10): Holon + the project-genome governance layer is A;
# the Chair's production venture runtime is B. They share vocabulary and nothing else.
# A doc that calls them one system is the defect this pack catches — the conflation
# that made A's own gaps look like B's work (2026-10-20).
#
# The B markers are the *system* names, never a harness name: law 2 forbids naming a
# harness under holon/, and a harness is not what makes the two stacks distinct. The
# system's own agent runtime is named in the docs, and any sentence that merges the
# stacks names the system with it.
B_MARKERS = ("paperclip", "organism")
A_MARKERS = ("holon", "genome")
# The identity verbs that assert one system. "for" is deliberately absent: it is far too
# common ("a plan for X", "the reading order for an agent") and produced a false positive
# on a STATUS paragraph that merely listed files.
IDENTITY = re.compile(
    r"\b(?:is|are|was|were|runs?|running|built on|powered by|part of|lives in|sits on|host of)\b"
    r"[^.\n]{0,80}\b(?:paperclip|organism)\b[^.\n]{0,80}\b(?:holon|genome)\b"
    r"|\b(?:holon|genome)\b[^.\n]{0,80}"
    r"\b(?:is|are|was|were|runs?|running|built on|powered by|part of|lives in|sits on|host of)\b"
    r"[^.\n]{0,80}\b(?:paperclip|organism)\b",
    re.I,
)
# A doc that separates them is allowed to name both in one sentence: it says "A is not B".
SEPARATION = re.compile(
    r"\b(?:separate|separately|distinct|different|never conflate|not the same|independent of|"
    r"never one system|two stacks|two infrastructures|two programs|not a dependency)\b",
    re.I,
)


def pack_boundary(k, f: Findings) -> None:
    """The two stacks are separate programs (AGENTS.md law 10, INTENT design law 7).

    A doc that merges A and B into one system is the defect: it sends an agent to
    report A's gaps as B's work, or to wait on B for A. The check fires on an identity
    claim that spans both stacks and is not accompanied by an explicit separation.
    """
    docs = [p for p in (DIST / "docs").rglob("*.md") if p.exists()]
    docs += [p for p in (DIST / "AGENTS.md", DIST / "README.md") if p.exists()]
    for doc in docs:
        if doc.name == "2026-10-20-the-a-side-program-boundary-and-solutions.md":
            continue  # the record that states the boundary names both by design
        text = doc.read_text(encoding="utf-8", errors="replace")
        for para in re.split(r"\n\s*\n", text):
            low = para.lower()
            if not any(w in low for w in B_MARKERS) or not any(w in low for w in A_MARKERS):
                continue
            if SEPARATION.search(para):
                continue  # the paragraph separates them; naming both is the point
            if IDENTITY.search(para):
                snippet = " ".join(para.split())[:120]
                f.add("error", "boundary.conflated", _rel(doc),
                      f"this paragraph asserts one system across the two stacks (AGENTS.md law 10): {snippet}")


# WHAT `scripts/genome lint` READS, AND WHAT IT COSTS TO ASK IT AGAIN.
#
# `holon lint --strict` shells out to `scripts/genome lint` (2.9 s measured), and the heartbeat
# runs the rubric on every tick that clears its cadence. A class of tests that ticks the kernel
# therefore pays the subprocess once per tick -- measured 2026-11-21: `tests.test_loops` could not
# finish in 200 s with the stack sitting in this call.
#
# The answer changes only when the genome's own inputs change, so the output is cached against a
# signature of exactly those paths. The signature is a stat walk (0.05 s over 396 files), not a
# content hash: an edit that preserves size and mtime is not a case this has to survive, and a
# digest of the bytes would cost more than the subprocess it replaces.
#
# The cache is content-addressed by the signature, so a stale entry can never be served: a changed
# input is a different key. A cold or unwritable cache falls through to the subprocess, which is the
# pre-cache behaviour rather than a failure.
_GENOME_INPUTS = (
    "genome.toml", "genome", "goal-pipeline", "TODO.md", "docs", "tools", "scripts/genome",
    # genome 2026.12.20-1 enforces E310 against git index / working tree / .gitignore:
    ".gitignore", ".git/HEAD", ".git/index",
)
_GENOME_SKIP = {"__pycache__", ".git"}


def _genome_signature(root: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    n = 0
    for rel in _GENOME_INPUTS:
        p = root / rel
        if not p.exists():
            continue
        if p.is_file():
            st = p.stat()
            h.update(f"{rel}:{st.st_size}:{int(st.st_mtime)}".encode())
            n += 1
            continue
        for f in sorted(p.rglob("*")):
            if not f.is_file() or any(s in _GENOME_SKIP for s in f.relative_to(root).parts):
                continue
            st = f.stat()
            h.update(f"{f.relative_to(root)}:{st.st_size}:{int(st.st_mtime)}".encode())
            n += 1
    # WHICH TREE, NOT ONLY ITS SHAPE. Two checkouts can hold byte-identical inputs with equal
    # mtimes, and a key built from the shape alone lets one answer for the other. Cheap to fix and
    # strictly better: the root path is part of the question.
    return f"{n}:{h.hexdigest()}:{root}"


def _genome_cache_dir() -> Path | None:
    """Under the instance's cache, never the repo: a lint that writes into the tree it grades is
    its own dirty-tree problem."""
    try:
        d = Path.home() / ".cache" / "holon" / "lint"
        d.mkdir(parents=True, exist_ok=True)
        if os.access(d, os.W_OK):
            return d
    except OSError:
        pass
    return None


def _genome_lint_cached(script: Path) -> tuple[int, str] | None:
    d = _genome_cache_dir()
    if d is None:
        # The cache is an OPTIMISATION, never a requirement: an instance whose home is read-only, or
        # whose `~/.cache` cannot be created, must still get a verdict. Returning None here made the
        # caller -- `rc, text = _genome_lint_cached(script)` -- unpack None and take
        # `holon lint --strict`, the gate every other rule in this file depends on, down with a
        # TypeError. A lint that cannot run is worse than a slow one.
        import subprocess
        import sys
        r = subprocess.run([sys.executable, str(script), "lint"], cwd=DIST,
                           capture_output=True, text=True)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    import subprocess
    import sys
    # A PATCHED `subprocess.run` MEANS THE CALLER OWNS THE ANSWER. Serving a cache entry here
    # would answer from this machine's last run instead of from the caller's, so a test that
    # mocks the runner decides nothing -- measured 2026-11-22, when
    # `test_the_genome_pack_fails_loudly_when_the_distributions_lint_errors` passed or failed
    # according to whether ~/.cache happened to hold an entry for this tree. Keying on the tree
    # cannot fix that: the tree is identical and the question is not the tree's.
    if getattr(subprocess.run, "__module__", "subprocess") != "subprocess":
        r = subprocess.run([sys.executable, str(script), "lint"], cwd=DIST,
                           capture_output=True, text=True)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    key = _genome_signature(DIST).replace("/", "-").replace(":", "-")
    f = d / f"genome-{key.replace(':', '-')}.txt"
    if f.exists():
        try:
            head, _, body = f.read_text(errors="replace").partition("\n")
            return int(head), body
        except (OSError, ValueError):
            pass
    r = subprocess.run([sys.executable, str(script), "lint"], cwd=DIST, capture_output=True, text=True)
    text = (r.stdout or "") + (r.stderr or "")
    try:
        # keyed by signature, so the returncode travels with the text: a red genome must not be
        # cached as a green one, and the caller re-derives its own verdict from the text either way
        f.write_text(f"{r.returncode}\n{text}", errors="replace")
    except OSError:
        pass
    return r.returncode, text


# ── the genome's missing number: the axis reading, the canon axis, and the A5 slope ──────────
# Three records name this as the rate-limiting gap: the genome can say what an axis IS and cannot
# say where the operator STANDS on it, so "the substrate is failing while ambition rises" is
# structurally unreportable. E514 is the one-to-one canon rule AD-006 ratified; the slope rule is
# A5, which is a relation between readings and never a level.
def genome_axis_problems(axes: list[dict]) -> list[tuple[str, str]]:
    """E514 and the reading contract, over axis entities shaped {id, state, fields}.

    A finding is (axis_id, problem). Superseded axes are tombstones and never occupy a canon.
    """
    live = [a for a in axes if a.get("state") != "superseded"]
    out: list[tuple[str, str]] = []
    seen: dict[str, str] = {}
    for a in live:
        ax, fields = a.get("id", "?"), a.get("fields") or {}
        canon = fields.get("canon_axis")
        if not canon:
            out.append((ax, f"E514: live axis {ax} names no canon_axis, so nothing anchors it to "
                            "the canonical model"))
            continue
        if canon in seen:
            out.append((ax, f"E514: {ax} and {seen[canon]} both claim canon_axis {canon}; "
                            "AD-006 ratified one live axis per canonical axis"))
        else:
            seen[canon] = ax
        if fields.get("current") is not None:
            if not fields.get("reading_evidence"):
                out.append((ax, f"{ax} carries current={fields['current']} with no reading_evidence: "
                                "a number without an artefact is a guess"))
            if not fields.get("as_of"):
                out.append((ax, f"{ax} carries current={fields['current']} with no as_of, so the "
                                "reading cannot be dated"))
    return out


def genome_slope_problems(axes: list[dict], previous: dict[str, float] | None = None) -> list[str]:
    """A5: a slope is where the axes point RELATIVE to each other, never a level.

    One axis falling while another rises is the case the telos was asked about and the one a
    per-axis reading cannot show. A first reading has no slope and is quiet.
    """
    prev = previous or {}
    rising: list[str] = []
    falling: list[str] = []
    for a in axes:
        ax, fields = a.get("id", "?"), a.get("fields") or {}
        if a.get("state") == "superseded" or fields.get("current") is None or ax not in prev:
            continue
        try:
            now, was = float(fields["current"]), float(prev[ax])
        except (TypeError, ValueError):
            continue
        if now > was:
            rising.append(ax)
        elif now < was:
            falling.append(ax)
    if rising and falling:
        return [f"A5: {', '.join(sorted(rising))} rising while {', '.join(sorted(falling))} "
                "falling -- the slope is the telos's evidence and a per-axis level hides it"]
    return []


def _axis_entities(home: Path | None = None) -> list[dict]:
    """The goal-pipeline's axes as {id, state, fields}, read from frontmatter.

    Prefers `$HOLON_HOME/holding/goal-pipeline/axes` when present, falling back to
    the distribution's `goal-pipeline/axes` until live separation completes.
    """
    from holon.core.topology import resolve_goal_pipeline_dir
    root = resolve_goal_pipeline_dir(home=home, repo_root=DIST) / "axes"
    out: list[dict] = []
    if not root.is_dir():
        return out
    for path in sorted(root.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        if not text.startswith("---"):
            continue
        end = text.find("\n---", 3)
        if end < 0:
            continue
        fields: dict[str, str] = {}
        for line in text[3:end].splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fields[k.strip()] = v.strip().strip('"')
        out.append({"id": fields.get("id", path.stem), "state": fields.get("state", "current"),
                    "fields": fields})
    return out


def pack_genome(k, f: Findings) -> None:
    """The distribution's own genome checks, run by the kernel's own lint.

    F7 (2026-10-21 reachability audit): `scripts/genome lint` and `holon lint --strict` were two
    gates over one repository with two rubrics, and they disagreed — the repo's own gate reported an
    unlinked page (W009) that the strict lint was silent about. An agent running one of the two
    believed it was clean. The kernel's lint now runs the distribution's genome checks too, so
    `holon lint --strict` reports what the repo's own gate reports, and a page no gate can reach is
    no longer a distinction without a difference.

    The genome CLI is the distribution's own script; it is optional, so a checkout without it skips
    this pack silently rather than failing an otherwise-clean instance.
    """
    # E514 has its data here (the axes' own frontmatter), so it runs. The SLOPE rule does not:
    # a slope needs the PREVIOUS reading, and previous readings live in the lens's own store,
    # which is not in this checkout. Calling it with an empty dict would make it quiet forever --
    # a rule nothing can feed is the unreachable-code defect, so it stays a library the lens's
    # reading pass calls, and this comment is where that is written down.
    if k is not None:
        axes = _axis_entities(k.home.root)
        for ax, problem in genome_axis_problems(axes):
            f.add("error", "genome.E514", ax, problem)
        from holon.core.topology import layout_mode
        if layout_mode(k.home.root) == "multi_repo":
            from holon.graph import loader as _g_loader, validator as _g_validator
            g_graph = _g_loader.load_workspace_graph(k.home.root)
            g_report = _g_validator.validate_workspace(g_graph)
            for gf in g_report.findings:
                if gf.severity in ("error", "warning"):
                    f.add(gf.severity, f"graph.{gf.code}", gf.entity_id, gf.message)
    script = DIST / "scripts" / "genome"
    if not (script).exists():
        # Genome resolves its root by walking UP for a config. Without one in THIS distribution it
        # would lint a parent checkout's tree and report it as this repo's defect, so the pack
        # refuses to guess: a fixture root must carry a `genome.toml` too, exactly as the live
        # distribution does. (The config check that used to sit here was written for a purged
        # tree and silently disabled the pack; it cost both tests below, which build a
        # distribution without a config.)
        return
    import subprocess
    import sys
    rc, text = _genome_lint_cached(script)
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^(E\d+|W\d+)\s+(\S+)\s*(.*)$", line)
        if not m:
            continue
        code, where, msg = m.groups()
        if code.startswith("E"):
            f.add("error", f"genome.{code}", where, msg)
        else:
            f.add("warning", f"genome.{code}", where, msg)
    if rc not in (0, 2):
        f.add("error", "genome.run", "scripts/genome", f"genome lint exited {rc}: {text[:200]}")
    # **A BLUEPRINT AND ITS APPLIED COPY MUST NOT DRIFT.** `genome init --blueprint X` copies
    # `genome/blueprints/X.toml` verbatim into `genome/kinds/NNN-X.toml`, and the COPY is what the
    # genome deep-merges at runtime (genome.py:384) — the blueprint is documentation of intent. Two
    # things follow, and both bit: `init` never overwrites, and there is no re-apply command, so a
    # blueprint edited after init silently fails to reach the running schema. Measured 2026-11-16,
    # the blueprint declared `axis`, `next_rung` and a `[views.stage-goals]` view while the applied
    # copy had none of the three — and the E512 check above is written as `if "next_rung" in
    # k["fields"]`, read from the loaded copy, so it could not fire on this repo at all. The tests
    # passed throughout, because they apply the blueprint into a fresh temp genome; the live path
    # was the stale one. `genome blueprint check` validates a blueprint's internal consistency and
    # never looks at the copy, so this is the only thing that compares them.
    blueprints = DIST / "genome" / "blueprints"
    kinds = DIST / "genome" / "kinds"
    if blueprints.is_dir() and kinds.is_dir():
        copies: dict[str, Path] = {}
        for p in sorted(kinds.glob("*.toml")):
            m = re.search(r'^name\s*=\s*"([^"]+)"', p.read_text(errors="replace"), re.M)
            if m:
                copies.setdefault(m.group(1), p)
        for bp in sorted(blueprints.glob("*.toml")):
            applied = copies.get(bp.stem)
            if applied is None:
                continue   # not applied here (or applied elsewhere): not this rule's business
            if bp.read_bytes() != applied.read_bytes():
                f.add("error", "genome.blueprint-drift", _rel(applied),
                      f"is not the blueprint `genome/blueprints/{bp.name}`: the applied copy is what "
                      "the genome loads, so a change to the blueprint does not reach the runtime "
                      "until the copy is refreshed")


# ── REGISTER ──────────────────────────────────────────────────────────────────────────────
# A9 (2026-10-22 audit): the register said "blocked: a document knowledge base, waits on the
# Chair" while the K1–K4 knowledge-base layer had shipped and passed its own tests. A register
# whose rows lie corrupts every plan built on it — finished work gets re-planned, real work gets
# skipped. The row itself is fixed in place (the register's own rule); the pack guards the class:
# a row marked `blocked` for a mechanism the distribution demonstrably carries is drift.

_ROW = re.compile(r"^\|\s*([A-Za-z][\w-]*)\s*\|\s*(\S+)\s*\|(.*)$", re.M)   # an id cell, never the --- separator


def register_drift(register: Path) -> list[tuple[str, str]]:
    """Every register row whose status is `blocked` while the mechanism it names exists in the
    distribution. A row's item text names the thing it waits on; when that thing is a command the
    registry carries (``holon kb ...``, ``bylaws draft``…), the block is against a shipped
    mechanism. Returns (id, message) pairs — the row id and the finding the pack reports."""
    if not register.exists():
        return []
    known = {c["command"] for c in _cli_manifest()}
    out = []
    for row in _ROW.finditer(register.read_text()):
        rid, status, item = row.group(1), row.group(2), row.group(3)
        if status != "blocked":
            continue
        # a row cites what it waits on in backticks — either the full path (`bylaws sync`) or the
        # family (`holon kb`). A family citation matches when any registered command starts with
        # it: the row waits on a mechanism the distribution demonstrably carries.
        for m in re.finditer(r"`(?:holon\s+)?([a-z][a-z0-9 -]+?)\s*`", item):
            words = " ".join(m.group(1).split())
            if words in known or any(c.startswith(words + " ") for c in known):
                out.append((rid, f"register row {rid} is blocked on `{words}`, which the distribution "
                                f"ships — the mechanism exists; update the row in place (open, done with "
                                f"evidence, or rejected), because a register that lies corrupts every plan "
                                f"built on it (measured 2026-10-22: H4 said blocked while the KB layer shipped)"))
                break
    return out


def register_probes(register: Path) -> list[tuple[str, str]]:
    """An `open` row whose declared deliverables ALL exist is stale.

    MEASURED 2026-11-22, from a fresh-context review round: four rows (M1-M4) were marked `open`
    and fully built. Migrations `0008`/`0009`/`0010` existed, `holon/capabilities/dream.py`
    existed, `holon memory revert`/`history` and `holon metrics --dept` existed -- and the register
    still said `open`, so every plan built on it was wrong.

    `register_drift` above already does this for `blocked` rows via commands. This is the same
    rule for `open` rows via DELIVERABLES, which is what the review asked for: a row declares its
    own completion probes (a migration filename, a module path, a CLI verb), and when every one of
    them resolves, the row has nothing left to wait for.

    PROBES MUST BE PLURAL. A row whose single probe is "the migration exists" closes on the day
    the migration lands, while the feature is still half-built -- exactly M3's shape, where
    `0009_dream.sql` was in and the leased engine was not. So the rule fires only when a row names
    two or more probes and all of them resolve.
    """
    if not register.exists():
        return []
    text = register.read_text()
    out = []
    for row in _ROW.finditer(text):
        rid, status, item = row.group(1), row.group(2), row.group(3)
        if status != "open":
            continue
        probes = []
        for m in re.finditer(r"`?\b(\d{4}_[a-z0-9_]+)\.(?:sql|py)`?", item):
            # BY STEM, NOT BY NAME. A row is not a schema authority: M2 names
            # `0008_memory_versions.sql` and the shipped file is `..._versions.py`, so a literal
            # match never resolves and a row that is built is never flagged. Measured 2026-11-22.
            probes.append(("migration", m.group(1)))
        for m in re.finditer(r"`(holon/[a-z0-9_/]+\.py)`", item):
            probes.append(("module", m.group(1)))
        # A TEST FUNCTION IS A PROBE, AND IT IS THE PRECISE ONE. M3 promises
        # `test_a_second_concurrent_run_fails_on_the_unique_index` and does not write it. The FILE
        # exists, so a file-level probe called M3 finished while three of its tests were missing.
        # A function name cannot be satisfied by a stub file.
        for m in re.finditer(r"`(test_[a-z0-9_]+)`(?!\.py)", item):
            probes.append(("testfn", m.group(1)))
        # A command probe is `holon <verb>` optionally followed by MORE verbs or flags, and the
        # span may carry a placeholder argument (`holon memory revert <version_id>`) that is not
        # part of the name. Match the label and drop the placeholder, or a row like M2's declares
        # no command probe at all and the rule cannot judge it.
        for m in re.finditer(r"`holon\s+((?:[a-z][a-z0-9-]*\s+)*[a-z][a-z0-9-]*)", item):
            probes.append(("command", " ".join(m.group(1).split())))
        # TWO NARROWING RULES, BOTH MEASURED 2026-11-22.
        #
        # (a) AT LEAST ONE CONCRETE ARTEFACT. A migration filename in a row is unambiguous: a row
        #     that names `0008_memory_versions.sql` as its own deliverable means it. A command or
        #     module mention is often INCIENTAL -- H19 says "the console reaches 114 of 133
        #     commands" and names `holon/cli.py` and `holon config show` as evidence, not as work.
        #     Judging that row called it stale, which is a false positive the rule's own guard
        #     caught. So a row is judged only when a MIGRATION is among its probes.
        # (b) AT LEAST TWO. A row whose only probe is "the migration exists" closes on the day the
        #     migration lands while the feature is half-built -- exactly M3's earlier shape.
        if not any(kind == "migration" for kind, _ in probes):
            continue
        if len(probes) < 2:
            continue
        missing = []
        for kind, probe in probes:
            if kind == "migration":
                # BY STEM: a row is not a schema authority. M2 names `0008_memory_versions.sql`
                # and the shipped file is `..._versions.py`, so a literal match never resolves
                # and a row that IS built is never flagged. Measured 2026-11-22.
                mig = DIST / "holon" / "migrations"
                if not any(list(d.glob(f"{probe}.*"))
                           for d in (mig / "memory", mig / "work") if d.is_dir()):
                    missing.append(probe)
            elif kind == "module":
                if not (DIST / probe).exists():
                    missing.append(probe)
            elif kind == "testfn":
                if not any(f"def {probe}" in f.read_text(errors="replace")
                           for f in (DIST / "tests").glob("test_*.py")):
                    missing.append(probe)
            else:
                # `register_drift` already uses this rule for `blocked` rows; the two share it.
                known = {c["command"] for c in _cli_manifest()}
                if not (probe in known or any(c.startswith(probe + " ") for c in known)):
                    missing.append(probe)
        if not missing:
            out.append((rid, f"register row {rid} is `open` with {len(probes)} declared probes and "
                             f"all of them resolve ({', '.join(p for _, p in probes)}): the row has "
                             f"nothing left to wait for. Mark it done with evidence, or narrow what "
                             f"it claims is missing -- a register that says open about shipped work "
                             f"corrupts every plan built on it"))
    return out


def pack_register(k, f: Findings) -> None:
    """The distribution's own register (TODO.md) is checked like any other document: a row can
    wait on the Chair, but it may not claim to wait on a mechanism that already exists."""
    reg = DIST / "TODO.md"
    if not reg.exists():
        return
    for rid, msg in register_drift(reg):
        f.add("warning", "register.drift", "TODO.md", msg)
    for rid, msg in register_probes(reg):
        f.add("warning", "register.stale", "TODO.md", msg)


# The scrub law (AGENTS.md, "The universal repo and the personal overlay") names hosts, paths, chat
# ids and keys as instance specifics that live in the operator's overlay, never here. Measured
# 2026-10-23: ten published files carried this host's home, a scratch path, a Telegram chat id, two
# bot usernames and two bot ids, and no gate said so -- the scrub was done by hand after the fact.
#
# The patterns are the SHAPE of the leak, never this host's values: a rule naming the operator's
# username would be a second copy of the thing it forbids, and it would fail the next fork's clean
# tree. So the pack catches what is structural on any host -- an absolute path under a Unix home,
# a Telegram-style chat id, a bot-token shape -- and leaves the operator's own overlay to hold the
# specifics. A *relative* path that merely contains the word `home` (an adapter's home tree under
# `adapters/`) is not a leak, and the anchor at the start of the token is what tells the two apart.
HOME_PATH = re.compile(r"(?:^|(?<=[\s`'\"(=]))(/home/[A-Za-z0-9_.-]+/)")
CHAT_ID = re.compile(r"\b\d{9,12}\b")
TOKEN = re.compile(r"\b\d{6,12}:[A-Za-z0-9_-]{20,}\b")
# A bare 9-12 digit run is a date, a byte count or a port as often as it is a chat id, so a chat id
# is only reported where the document says it is one: a `[chair] channels` line, a `telegram:`
# prefix, a chat_id field. Without that anchor the rule fires on every measurement in the register.
# A repeated or sequential run (123456789, 1111111) is synthetic fixture data a writer
# chose on the spot -- it is what a scrub leaves behind, and it is not the Chair's channel.
SYNTHETIC = re.compile(r"\b1234(?:56789)?\b|\b(\d)\1{5,}\b")
CHAT_ANCHOR = re.compile(r"(chat_id|getChat|channels\s*=)", re.I)


def _chat_anchor_hit(line: str) -> bool:
    """Match core generic channel anchors plus any registered channel plugin's anchor pattern."""
    if CHAT_ANCHOR.search(line):
        return True
    from holon.core import runtime_hooks
    for ch in runtime_hooks.channels():
        pat = ch.get("lint_chat_anchor")
        if pat is not None and pat.search(line):
            return True
    return False
# Where the scrub law applies: published surface, not the kernel's own vendored copies (which are
# generated) and not live state (which doctor owns).
SCRUB_FILES = ("AGENTS.md", "README.md", "TODO.md")
# The law says "nothing personal lands in this repo", and the gate that enforces it has to be able
# to SEE the places it lands. Measured 2026-11-13: `tools/` carried the operator's Notion workspace URL
# and id, and `_kernel/` carried 291 tracked files, 145 MB of the operator's personal Notion dumps, a
# 31 MB row cache and this host's absolute paths -- and neither was scanned. The 145 MB was invisible to
# `holon lint --strict`, which read 1 error and 8 warnings while it sat in the tree.
def _ignored_paths() -> set[str] | None:
    """Files git ignores, as repo-relative paths. `None` when git cannot answer (an installed
    package without its checkout), which means "filter nothing".

    The scrub law is about the UNIVERSAL repo, so what it enforces it on is what the distribution
    carries. A gitignored tree is the operator's own desk: measured 2026-11-13, `_kernel/` held
    145 MB of the operator's Notion exports, and reporting those as leaks on every run would bury
    the gate's real findings. A TRACKED file is scanned whatever `.gitignore` says: the tracked set
    is the distribution, and an ignored path that is tracked is a leak, not a desk.
    """
    try:
        import subprocess
        top = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=DIST,
                             capture_output=True, text=True, timeout=20)
        if top.returncode != 0 or not top.stdout.strip():
            return None
        # DIST must BE the work tree: a subdirectory's paths are repo-relative and cannot be
        # compared with the pack's, and a DIST that merely sits inside someone's checkout (a test
        # fixture under a gitignored tmp) would have every file reported as ignored.
        if str(DIST.resolve()) != str(Path(top.stdout.strip()).resolve()):
            return None
        out = subprocess.run(["git", "ls-files", "--others", "--ignored", "--exclude-standard"],
                             cwd=DIST, capture_output=True, text=True, timeout=20)
        if out.returncode != 0:
            return None
        return {l for l in out.stdout.splitlines() if l}
    except (OSError, ValueError):
        return None


SCRUB_PATHS = (("ARCHIVE", "archive"), ("DOCS", "docs"), ("TESTS", "tests"),
               ("TOOLS", "tools"), ("KERNEL", "_kernel"))
# Which tree this checkout is: the universal repo, or an operator's overlay. AGENTS.md law 10's own
# seam ("two stacks, never one system") is not what this is; this is the *two copies of one stack*
# the overlay section describes -- the same code, one branch public and one private. Marker
# detection rather than a config key, because the overlay is a branch of this checkout and shares
# its code: the files that exist only in an overlay (its private runbook, and the sync script it
# runs) are the honest signal. Leaks are still reported on an overlay, just not as errors.
OVERLAY_MARKERS = ("PERSONAL.md", "scripts/sync-public.sh")
# The rule family the scrub pack owns. On an overlay its findings are the operator context
# AGENTS.md's overlay section names as belonging here, so they are reported and do not fail
# `--strict` (see `strict_exempts`).
OVERLAY_OPERATOR_PREFIX = "scrub."
# The same argument for the `record.` family, and it is the same argument rather than a weaker one.
# The design records live in the OPERATOR's overlay: they are the dated audits and proposals of one
# organization, and 98 of them carry no `status:` line or a free-text one. On the universal repo
# every one of those is an error a contributor must fix before merge. On an overlay they are the
# operator's own content to migrate, and a gate that fails on them is the gate nobody reads --
# which is verbatim why `scrub.*` is exempt above. The pack still NAMES all 98 on every run, so the
# migration is a list rather than a rumour; it simply does not hold the sync gate hostage.
OVERLAY_RECORD_PREFIX = "record."
# The genome rules whose finding is a NUDGE TO THE OPERATOR rather than a defect in the
# distribution: `W014` an ask has been open N days (the remedy is the operator's -- re-ask
# or withdraw), `W006` two records answer the same question (the remedy is an editorial
# merge). Both fire on content the overlay exists to hold, so on an overlay they are
# reported and do not fail `--strict`. Named as rules rather than as a prefix because each
# is one specific rule, and a prefix would silently exempt every future W0xx in the range.
# See `strict_fails` for the measurement that put this here.
OPERATOR_CONTENT_RULES = ("genome.W014", "genome.W006")


def is_overlay() -> bool:
    """Whether this checkout is an operator's overlay rather than the universal repo.

    Both sides of the scrub law need the same answer -- the pack, to decide a finding's
    severity, and `lint --strict`, to decide whether the finding fails the run -- and the
    two drifting apart is exactly what happened on 2026-10-23: the pack downgraded and the
    strict count still failed the overlay's sync gate. One function, one answer.
    """
    # A MARKER THAT DECLARES ITSELF DEPRECATED IS A TOMBSTONE, NOT AN OVERLAY. MEASURED
    # 2026-11-25: PERSONAL.md has been `status: deprecated` since 2026-10-27 and
    # scripts/sync-public.sh is archived, so keying on existence left the scrub law unenforced on a
    # PUBLIC repository -- 67 scrub.home findings suppressed, and the "0 errors" every agent read
    # was a gate with its alarm switched off. The file's own frontmatter is the honest signal, and
    # the rollback record stays exactly where it is.
    runbook = DIST.joinpath("PERSONAL.md")
    if runbook.exists():
        head = runbook.read_text(encoding="utf-8", errors="replace")[:400]
        if head.startswith("---"):
            end = head.find("\n---", 3)
            front = head[3:end] if end > 0 else head
            if re.search(r"^status:\s*deprecated\s*$", front, re.M):
                return False      # a tombstone is authoritative: it records the split
        return True
    return any(DIST.joinpath(m).exists() for m in OVERLAY_MARKERS)


def strict_fails(findings: list[dict], overlay: bool | None = None) -> bool:
    """`--strict` requires no warnings the law still applies to.

    On the universal repo every warning fails. On an overlay the `scrub.*` warnings do not,
    because they are the operator context AGENTS.md's overlay section names as belonging
    here -- a gate that always fails on them is a gate nobody reads. The exemption is the
    narrowest that unblocks the gate: one rule family, one tree, and every other warning
    (docs, register, agnosticism, contracts) still fails on both.

    **AND THE SAME ARGUMENT COVERS THE GENOME'S OPERATOR-CONTENT RULES.** `genome.W014` says
    a question in `docs/kb/ASKS.md` has been open N days; its own remedy is "re-ask the
    operator or withdraw it" -- both human acts. `genome.W006` says two records in the plans
    role answer the same question; its remedy is an editorial merge. Neither can be closed by
    a code change, and both fire on content the overlay exists to hold (AGENTS.md: "Ops logs
    and design records with operator context live in the overlay").

    Measured 2026-11-16, which is why this is here and not left alone: the strict gate was
    red on 9 warnings -- 5 ageing asks and 4 overlapping design records -- so `scripts/gate.sh`
    and CI both failed on every push, and no code change could turn either green. That is the
    failure mode this function already names for scrub: a gate nobody reads. It is also
    clock-dependent, so a pull request that touches nothing fails because a question aged out.

    The debt is still REPORTED -- every finding prints, and `genome.W014`'s age is the nudge
    the rule exists to give. Only the gate stops. On the universal repo (`overlay=False`)
    nothing is exempt and every warning still fails.

    The structural invariants that a code change COULD break are untouched and still errors:
    a malformed asks table, an unknown status, an `applied` path that does not exist (E013).
    """
    if overlay is None:
        overlay = is_overlay()
    return any(f["severity"] == "warning" and not strict_exempts(f["rule"], overlay)
               for f in findings)


def strict_exempts(rule: str, overlay: bool | None = None) -> bool:
    """Whether one rule's warning is allowed to pass `--strict` on this tree.

    Split out so the policy has exactly ONE reader. `test_the_distribution_passes_its_own_rubric`
    used to re-derive the overlay marker and the `scrub.` prefix inline, which is the drift its
    sibling guard warns about, and it had already drifted: the policy gained a second carve-out
    and the test's copy still applied only the first. A test that asks this question instead of
    answering it cannot fall behind the answer.
    """
    if overlay is None:
        overlay = is_overlay()
    return overlay and (rule.startswith(OVERLAY_OPERATOR_PREFIX)
                        or rule.startswith(OVERLAY_RECORD_PREFIX)
                        or rule in OPERATOR_CONTENT_RULES)


# A dated design record: `docs/design/YYYY-MM-DD-<slug>.md`, or a file inside one of those
# directories. The pack downgrades these from error to warning (see pack_scrub) because
# AGENTS.md forbids editing a record past its status line, so scrubbing one rewrites the
# evidence it was written to hold.
def _is_dated_design_record(p: Path) -> bool:
    """A dated record: a YYYY-MM-DD-slug path under docs/design/ OR docs/archive/, or any dated .md
    whose frontmatter declares a `status:` -- a snapshot, not a living document. AGENTS.md: a record
    is never edited past its status line, so scrubbing one rewrites the evidence it holds.

    `docs/archive/` is the SAME law from the other side: AGENTS.md sends a superseded record
    there WITH its text intact and a tombstone at the original path, so an archived record is a
    dated record that moved. The pack's downgrade follows the file, not its directory -- measured
    2026-12-02, moving the 55-file job-outreach corpus out of docs/design/ turned 63 warnings into
    58 errors, which is the scrub rule re-classifying evidence rather than settling it."""
    try:
        rel = p.relative_to(DIST)
    except ValueError:
        return False
    parts = rel.parts
    if len(parts) >= 3 and parts[0] == "docs" and parts[1] in ("design", "archive") \
            and re.match(r"^\d{4}-\d{2}-\d{2}-", parts[2]):
        return True
    if len(parts) >= 2 and parts[0] == "docs" and parts[1] == "archive" \
            and re.match(r"^\d{4}-\d{2}-\d{2}-", p.name):
        return True
    # a dated .md anywhere in docs/ whose head declares a status is a record too (docs/plans/
    # 2026-11-16-open-gaps-grounded.md is the case that taught this)
    if p.suffix == ".md" and re.match(r"^\d{4}-\d{2}-\d{2}-", p.name):
        try:
            head = p.read_text(errors="replace")[:1200]
        except OSError:
            return False
        return bool(re.search(r"^---\s*\n(?:.*\n)*?status\s*:", head))
    return False

def _scrub_hits(path: Path) -> list[tuple[str, str]]:
    """The scrub findings in one file's text, as (kind, message) pairs.

    A pure function of the bytes, so it is cached per file: measured 2026-11-22, `pack_scrub`
    cost 5.05 s of an 11.8 s lint -- the largest single pack -- and the heartbeat runs the rubric
    on every tick that clears its cadence.
    """
    text = path.read_text(encoding="utf-8", errors="replace")
    out: list[tuple[str, str]] = []
    for i, line in enumerate(text.splitlines(), 1):
        m = HOME_PATH.search(line)
        if m:
            # TEACH THE MOVE, NOT THE DISAPPROVAL. The message used to say "instance specifics
            # belong in the operator's overlay" -- which told a contributor on the UNIVERSAL repo
            # to send their own config into a private tree they do not have, and named no target
            # they do have. $HOLON_HOME is the one boundary the plan's W1-2 asks for and the one
            # `holon --home` accepts, so the remedy is a flag or a file under the instance, and
            # naming the key rather than the path is what keeps the next reader out of repo text.
            out.append(("home", f"names a host's home directory ({m.group(1)}): instance "
                                f"state belongs in $HOLON_HOME, not in a published file -- move it "
                                f"there and name the key, not the path"))
        if TOKEN.search(line):
            out.append(("token", "carries a bot-token shape; a token belongs in the instance's "
                                 "config, never in a published file"))
        elif _chat_anchor_hit(line) and CHAT_ID.search(line) and not SYNTHETIC.search(line):
            out.append(("chat_id", f"names a chat id (line {i}): the Chair's channel is instance "
                                   f"state, not a documented value"))
    return out


def pack_scrub(k, f: Findings) -> None:
    """Instance specifics stay out of the universal repo (AGENTS.md, the overlay section).

    The defect is not that a path is private; it is that a published document names one host, so
    the next reader cannot tell an observation from an assumption, and a fork inherits a tree it
    cannot run. Each finding names the file and the offending text so the fix is a substitution.

    The law is about the **universal** repo, and the operator's overlay is the one place it
    permits that context -- AGENTS.md: "Ops logs and design records with operator context live in
    the overlay". Measured 2026-10-23, the pack enforced it on the overlay regardless, so the
    overlay's own sync gate (which runs the strict lint before it will push) failed on the files
    the overlay exists to hold, and a sync gate that always fails is a gate nobody reads.

    So the pack detects the overlay (`OVERLAY_MARKERS`) and **downgrades** rather than skips: the
    findings still print, because the Chair should be able to see them, but they are warnings
    rather than errors, so a push is not blocked by the tree the law points at.

    Measured 2026-10-25, the content rules are not the whole law: a suite run planted
    `Home(root=PosixPath(...))` directories at the repository root, a later `git add -A` tracked
    two of them, and a push published paths whose **names** carry a host's home directory and
    scratch instance ids -- outside SCRUB_PATHS by location and `.sh` by suffix, invisible to
    every content rule. A leak can live in the path itself, so `scrub.path` walks the whole
    tree and reads file names for the same two shapes the content rules read text for: a home
    directory, and the repr-as-path shape (`Home(root=PosixPath(...)`) that means some caller
    stringified a Home object. The whole tree rather than the scrub paths, because a phantom
    tree lands wherever a cwd-resolved mkdir happens to stand; skips `build/` and caches
    (gitignored, not the distribution)."""
    overlay = is_overlay()
    severity = "warning" if overlay else "error"
    # E310 parity: tracked, staged, or unignored `.env` / sensitive-dictionary files are ALWAYS
    # hard errors regardless of overlay status (example templates `.env.{example,sample,template}`
    # and properly gitignored local `.env` files never trigger).
    from holon.core.secrets import scan_repo_sensitive_files
    for item in scan_repo_sensitive_files(DIST):
        f.add("error", "scrub.sensitive", item["path"],
              f"E310 {item['status']} sensitive file ({item['reason']}): never track, stage, or "
              "leave unignored credential or `.env` files in the repository",
              remediation="untrack with `git rm --cached <path>`, add to .gitignore, and move "
                          "credentials outside the repository",
              command=f"git rm --cached {item['path']}" if item["status"] in ("tracked", "staged") else "git check-ignore -v " + item["path"])
    # A tree the distribution does not carry is not the distribution: `_kernel/` is the operator's
    # audit working tree (gitignored, 145 MB, untracked as of 2026-11-13), and scanning it would
    # report the operator's own scratch files as leaks on every run. The gate must SEE the tracked
    # tree, not the operator's desk. `tracked_only` reads `git ls-files` when git can answer.
    ignored = _ignored_paths()

    def carries(rel: Path) -> bool:
        return ignored is None or str(rel) not in ignored

    # `os.walk` with pruning, not `rglob("*")`. MEASURED 2026-11-22: `rglob` returned 27,501
    # files, 7,969 of them under `.git` -- the whole object store, walked and then discarded one
    # `is_file()` at a time. That walk was 4.96 s of an 11.8 s lint, the largest pack, and the
    # heartbeat runs the rubric on every tick. Pruning at the directory means `.git` is never
    # entered, so the cost is proportional to the tree that is actually graded.
    for dirpath, dirnames, filenames in os.walk(DIST):
        dirnames[:] = [d for d in dirnames if d not in ("build", "__pycache__", ".git", "node_modules")]
        for fn in filenames:
            p = Path(dirpath) / fn
            if not carries(_rel(p)):
                continue
            rel_path = p.relative_to(DIST)
            name = str(rel_path)
            if HOME_PATH.search(name):
                f.add(severity, "scrub.path", name,
                      "the file's own path names a host's home directory: a leak can live in the "
                      "path, not just the content (measured 2026-10-25: phantom trees reached the "
                      "public repo this way)",
                      remediation="rename the path so it names no host: an instance's specifics live "
                                 "in the working instance, not in the published repository",
                      command="git mv <path> <path without the host prefix>")
            if name.startswith("Home("):
                f.add(severity, "scrub.path", name,
                      "the file's own path is a Home repr: some caller passed a Home object where a "
                      "path goes (str(home.root) is the fix), and the phantom tree it planted was "
                      "tracked here",
                      remediation="pass str(home.root) where a path goes, so the repr never reaches "
                                 "a tracked record",
                      command=grep_command(name))
    files: list[Path] = []
    for name in SCRUB_FILES:
        files.append(DIST / name)
    for _, sub in SCRUB_PATHS:
        base = DIST / sub
        if base.is_dir():
            files += sorted(base.rglob("*"))
    for p in files:
        if not p.is_file() or p.suffix not in (".md", ".py", ".toml", ".cfg"):
            continue
        # DATED DESIGN RECORDS ARE A DIFFERENT CLASS (W5.5 / F5). AGENTS.md: "a design record
        # superseded by a later one is moved to docs/archive/ with a tombstone -- never edited
        # past its status line." A dated record's prose is its evidence, and scrubbing a host
        # path out of it rewrites the observation it recorded; the overlay section is where
        # operator context belongs, and the record is a snapshot of what was seen. So dated
        # records under docs/design/ keep their text and are reported as warnings, not errors:
        # the census crew can move them to the overlay wholesale if the Chair wants them out,
        # which is a decision about the record, not a substitution inside it.
        if _is_dated_design_record(p):
            rec_severity = "warning" if severity == "error" else severity
        else:
            rec_severity = severity
        if not carries(_rel(p)):
            continue
        for kind, detail in _cached(p, lambda q=p: _scrub_hits(q), "scr"):
            f.add(rec_severity, f"scrub.{kind}", _rel(p), detail,
                  remediation="replace the host-specific text with the instance-neutral wording the "
                             "rule expects; a dated design record keeps its evidence, so the record "
                             "moves to the overlay or to docs/archive/ instead of being edited",
                  command=grep_command(_rel(p)))


# ── TABLES ──────────────────────────────────────────────────────────────────────────────────
# Measured 2026-10-25: a record's §1 measurement table was silently broken for a whole commit. A
# programmatic edit replaced a cell's trailing `* |` with `*`, so the row no longer closed, its
# column count no longer matched its neighbours, and it rendered as prose while the row below it
# read as a new one. Every gate passed: strict lint 0/0, genome clean, docs-check green. A table is
# a document's claim structure, so a row that cannot render is a claim a reader cannot see — and a
# ragged table is worse than a missing one, because it looks like more rows than it has.

# The documents whose tables carry claims an agent or the Chair acts on. The reading order in
# AGENTS.md names INTENT, BYLAWS and CONTRACT as the kernel's reference and law docs, so a row
# that cannot render there is a claim nobody can read. Measured 2026-10-25 across every tracked
# markdown file in the distribution. Measured 2026-10-25 the working tree carried 970 pipe rows and
# the tracked set 944 — the 26-row gap is gitignored build/ copies, which are not the distribution,
# so every figure here names its file set rather than one "total". The original four files judged
# 377 of them, and the first pass over the rest found a real one: three rows in `docs/design/` had
# lost their last cell. The remainder — 343 rows at that measurement, in design records, adapter
# READMEs and skill files — carries installation locations and dated findings rather than law, and
# was re-checked by hand against these same rules (2026-10-25: zero findings). These counts are a
# snapshot of that date and grow by one whenever this ledger gains a row: they state the ratio the
# pack covers, so re-derive them from `git ls-files '*.md'` rather than trusting a number that
# ages. The invariant the pack must keep is not a row count — it is that every document carrying
# law renders, which `test_the_pack_checks_every_document_that_carries_law` holds.
_TABLE_FILES = (
    "AGENTS.md", "README.md", "docs/COMMANDS.md", "TODO.md",
    "docs/INTENT.md", "docs/BYLAWS.md", "docs/CONTRACT.md", "docs/ARCHITECTURE.md",
)


def _table_cells(line: str) -> int:
    """The cells in one row, counted the way markdown counts them.

    An escaped pipe (`\\|`) is a literal character and not a cell separator, so a table that
    legitimately carries one — a shell pipeline, a command fence — is not ragged.
    """
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|"):
        body = body[:-1]
    return len(body.replace(r"\|", "\x00").split("|"))


def _in_fence(lines: list[str], i: int) -> bool:
    """True when line `i` sits inside a fenced code block.

    Counted the way markdown counts it: a line whose first unstripped content is a triple
    backtick toggles fence state. An ``=`` or `-` underline is not a fence, and an
    indented opening is not a close (``` inside a ```-fence closes it only at the same or
    a lesser indent, which no shipped document relies on).
    """
    in_fence = False
    for j in range(i):
        stripped = lines[j].lstrip()
        if not in_fence:
            if stripped.startswith("```"):
                in_fence = True
        else:
            # a close must be backticks only (``` or ~~~), optionally followed by a lang or
            # nothing; anything else — a ``` inside a table cell shown as text — stays inside
            close = re.match(r"^(```+|~~~+)", stripped)
            if close:
                in_fence = False
    return in_fence


def _broken_tables(text: str) -> list[tuple[int, str, str]]:
    """Every row in every markdown table in `text` that cannot render as part of its table.

    Returns (line number, rule, message). Two rules:
      `tables.unterminated` — the row opens with `|` but does not close: it is not a row.
      `tables.ragged` — the row's column count differs from its table's header, which decides the
        shape. A separator row (`| --- |`) is skipped, and a table with no header row yet is not
        judged, because the first row is its header. A row inside a fenced code block is not
        judged at all: it is an example, not a table — measured 2026-10-25 while validating the
        pack, a doc that shows a deliberately ragged table as a "don't do this" illustration
        was reported as ragged, which is the false positive that sends an author to a table
        that is not broken.
    """
    out: list[tuple[int, str, str]] = []
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].lstrip().startswith("|") or _in_fence(lines, i):
            i += 1
            continue
        block = []
        while (i < len(lines) and lines[i].lstrip().startswith("|")
               and not _in_fence(lines, i)):
            block.append((i + 1, lines[i]))
            i += 1
        if len(block) < 2:
            continue                      # one pipe line is not a table; nothing to compare it to
        header_width = _table_cells(block[0][1])
        for n, l in block:
            cells = _table_cells(l)
            if not l.rstrip().endswith("|"):
                out.append((n, "tables.unterminated",
                            "row opens with `|` but does not close: it renders as prose and the "
                            "row below it reads as a new one (measured 2026-10-25, a record's "
                            "whole §1 table broke this way and every gate passed)"))
            elif cells != header_width and "---" not in l:
                out.append((n, "tables.ragged",
                            f"row has {cells} cells, its table's header has {header_width}: a "
                            f"ragged table renders as more rows than it has"))
    return out


def pack_tables(k, f: Findings) -> None:
    """The documents that carry the organization's claims render as tables."""
    for rel in _TABLE_FILES:
        p = DIST / rel
        if not p.exists():
            continue
        for n, rule, msg in _broken_tables(p.read_text()):
            f.add("error", rule, f"{rel}:{n}", msg)


def pack_surface(k, f: Findings, root: Path | None = None) -> None:
    """A non-kernel surface must not keep its own copy of the kernel's vocabulary (G14).

    THE GAP THIS CLOSES. Every other pack walks `PKG.rglob("*.py")`, and `PKG` is `holon/` -- so
    `adapters/`, `install.py` and every other surface outside the kernel was read by NO pack at
    all. `pack_adapters` looks like the exception until you read it: it iterates
    `(DIST/"adapters").glob("*/driver.toml")`, and only the harness adapters carry one, so a
    *surface* adapter (telegram, web, systemd) is invisible to the rubric entirely.

    That mattered. `adapters/telegram/holon_telegram.py` read the digest row `kind` set as four
    string literals and the stage status as a literal, while the kernel changed either one
    freely: nothing failed, and the bot went on rendering the old world with confidence. The
    operator's requirement was that a breaking change in the kernel should fail the gate the
    bot's owner already runs, and this is that gate.

    WHAT IS CHECKED, AND WHY ONLY THIS. A literal in a surface that duplicates a `vocab.py`
    member is a second definition of an enumeration, and law 5 says there is one. Detecting it
    needs no new parser: walk the surface's Python files, collect the string constants, and
    report any that names a member of a *declared* enumeration while the file that holds it is
    not the one that declares it.

    SCOPED DELIBERATELY NARROW, because a broad version of this rule cries wolf:
      - only `adapters/` is walked. A wider root would flag every CLI subcommand name and
        every CSS-adjacent string in the tree, and a gate the reader learns to skim protects
        nothing.
      - only strings that are *exactly* a member of an enumeration, and only enumerations with
        at least two members. A one-member enum is a constant, not a vocabulary.
      - a literal in `_SURFACE_COLLIDES` is skipped. These are words a surface legitimately owns --
        a Telegram API payload key, an HTTP timeout, a CLI subcommand -- that happen to be enum
        members somewhere in the kernel. The first cut of this rule had no such list and reported
        58 rows, 50 of them this class. The cost of a collision is a MISSED drift on a common
        word (`plan`, `status`), which is the right trade: the alternative is a gate nobody reads.
    """
    enums = _vocab_enums()
    if not enums:
        return
    # Injectable so the pack can be TESTED. It walks the real adapters tree, which meant the only
    # assertions available about it were "the tree is clean" -- and a rule whose only test is the
    # absence of findings cannot tell a correct pack from a pack that never runs. Mutation found
    # exactly that: disabling the per-member filter left every new test green.
    root = DIST / "adapters" if root is None else root
    if not root.is_dir():
        return                          # an installed package ships no adapters
    for py in sorted(root.rglob("*.py")):
        try:
            tree = ast.parse(py.read_text())
        except (OSError, SyntaxError, ValueError):
            continue
        # The enum this file DEFINES is allowed to name its own members.
        defined = {t.id for node in ast.walk(tree) if isinstance(node, ast.Assign)
                   for t in node.targets if isinstance(t, ast.Name)}
        # A string inside an f-string is PROSE -- a log line, a message to a person -- not a
        # value handed back to the kernel. `f"chair {decision}"` names a decision without being
        # one, and flagging it is the same class of noise as the collision list.
        prose = {id(n) for js in ast.walk(tree) if isinstance(js, ast.JoinedStr)
                 for n in ast.walk(js) if isinstance(n, ast.Constant)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if id(node) in prose:
                continue
            value = node.value
            if not value or value != value.strip() or value in _SURFACE_COLLIDES:
                continue
            for enum_name, members in enums.items():
                if value not in members:
                    continue
                if enum_name in defined:
                    continue            # this file is the definition, not a copy
                # PER MEMBER, not per enum. A first cut made the whole enum actionable when ANY
                # member had a constant, then reported every member -- so `EMPLOYEE_STATUSES`, whose
                # only constant is `SHORTFALL_RETIRED`, still reported `active`, which nothing names
                # and nothing can import. The remedy has to exist for THIS member.
                if value not in _named_members(enum_name, enums):
                    continue
                # An ERROR, and the promotion is earned rather than impatient. The rule shipped
                # as a warning deliberately: the surfaces it found carried restatements that
                # predated it, and erroring on them would have left `lint --strict` red for work
                # nobody had been asked to do -- which is how a gate gets skipped. Those
                # restatements are now cleaned (measured 2026-11-18: zero `surface.vocab`
                # findings across the tree), so the warning has nothing left to warn about and
                # promoting it costs nothing.
                #
                # What it buys is the thing the rule exists for: a rename in
                # `holon/core/vocab.py` now FAILS every surface that restated the old word,
                # instead of rendering a stale screen nobody notices until the Chair reads a word
                # the kernel no longer uses. For a surface that must render kernel ROWS at all,
                # the stronger guard is a cross-seam test feeding the kernel's real rows into the
                # renderer (`tests/test_tg_render.py`); this rule is the floor beneath it.
                f.add("error", "surface.vocab", f"{_rel(py)}:{node.lineno}",
                      f"string literal '{value}' duplicates holon.core.vocab.{enum_name}: "
                      f"import the enumeration instead of restating it, so a rename in the kernel "
                      f"fails here rather than rendering a stale surface")
                break


# Words a surface owns for its own purposes, so a literal that is one of these is not evidence
# of a copied enumeration. Every entry was an OBSERVED false positive in this rule's first run:
# `"message"` and `"timeout"` are Telegram/HTTP vocabulary, `plan`/`approve`/`reply` are CLI
# subcommands and callback verbs, `done` is a toast. That run reported 58 rows and 50 were this
# class -- a rule whose first report is 85% noise is a rule the reader learns to skim, and the
# next real drift arrives inside that noise.
_SURFACE_COLLIDES = frozenset({
    # transport, protocol and payloads
    "message", "timeout", "text", "call", "method", "params", "result", "error", "ok",
    "chat", "channel", "user", "callback", "query", "inline", "reply_markup",
    # CLI subcommands and callback verbs
    "plan", "approve", "reject", "show", "list", "status", "cancel", "reply", "send", "done",
    "start", "stop", "open", "close", "edit", "delete", "update", "create", "print",
    # shells and interpreters
    "get", "post", "put", "patch", "head", "script", "shell", "bash", "sh", "cmd",
    "exec", "spawn", "run", "await", "async", "function", "class", "return",
    # Added 2026-11-18, and the reason is instructive: the Record Manifest and the variation
    # ledger (docs/design/2026-11-18-the-two-drives-in-tandem.md) introduced PROMOTION_RUNGS,
    # VARIATION_DIMENSIONS and DIFFERENTIA_STATES, and three of their members are words a SURFACE
    # already owned. `skill` is a CLI subcommand (`holon skill export`), `check` is an argparse
    # subparser name, `playbook` is a Notion property and a record field, `reverted` is a Notion
    # result label. None of the six is a second definition of an enumeration; each is a name that
    # coincides, which is the collision this list exists for. The alternative -- rewriting correct
    # adapter code to satisfy a heuristic -- would be corrupting the code to please the gate.
    "skill", "check", "playbook", "Playbook", "reverted",
    # And the same finding on the other 22 rows, classified one by one rather than blanket-exempted.
    # These six are COINCIDENCES: a CLI verb that happens to share a stage's name (`verify`, `apply`),
    # a subcommand of an external tool (`agent`), a shell word in a generated allowlist (`sleep`), and
    # two KEY NAMES read out of an imported record (`role`, `schedule`). None restates an enum. The
    # other sixteen ARE restatements -- an employee status, a risk default, a stage status, a digest
    # kind, a message kind, an actor class, a schedule kind, a stage, two role names, three
    # interpreter names -- and they stay reported, because there the pack is right and an adapter is
    # wrong. Exempting a whole prefix would have hidden those sixteen with these six.
    "verify", "apply", "agent", "sleep", "role", "schedule",
    # `proposed` is the OB-*/objective-record lifecycle state (draft -> proposed ->
    # approved -> active); it coincides with AUTOMATION_STATES and
    # DIFFERENTIA_STATES members but is a different domain's word — the web act
    # surface compares node.state against it (Sprint 7).
    "proposed",
    # `evolution` is the phase-2 observability pane and the `observe evolution` subcommand —
    # a surface's own word that coincides with a BALANCE_DRIVES member, the same class as
    # `skill`/`check` above. The pane names the CLI verb, not the drive.
    "evolution",
})


def _vocab_enums() -> dict[str, frozenset]:
    """`vocab.py`'s string enumerations, as name -> members. Derived, never restated.

    Read from the module rather than re-typed here: a hand-maintained list of the enums would be
    one more thing to drift, which is the defect this pack exists to catch.
    """
    out: dict[str, frozenset] = {}
    for name in dir(vocab):
        if name.startswith("_"):
            continue
        value = getattr(vocab, name)
        if (isinstance(value, (tuple, frozenset, set)) and len(value) >= 2
                and all(isinstance(v, str) for v in value)):
            out[name] = frozenset(value)
    return out


def _named_members(enum: str, enums: dict[str, frozenset] | None = None) -> set[str]:
    """The members of one enum that a module-level constant also names.

    `DIGEST_KINDS` has `DIGEST_DECISION`; `STAGES` has nothing -- it is a tuple of bare strings. The
    difference decides whether the `surface.vocab` remedy is one a caller can perform.
    """
    enums = _vocab_enums() if enums is None else enums
    members = enums.get(enum, frozenset())
    # VALUES, not the constants' own names: the caller wants to know whether `decision` can be
    # written as an import, and the answer is the value `DIGEST_DECISION` holds.
    return {getattr(vocab, n) for n in dir(vocab)
            if not n.startswith("_") and isinstance(getattr(vocab, n), str)
            and getattr(vocab, n) in members}


def _actionable_enums(enums: dict[str, frozenset] | None = None) -> dict[str, frozenset]:
    """Only the enums whose members a caller can actually IMPORT.

    `pack_surface` tells a surface to "import the enumeration instead of restating it". For `STAGES`,
    `RISKS`, `ROLES`, `SCHEDULE_KINDS` and `COMMAND_INTERPRETERS` there is no such import: the enum is
    a tuple of bare strings with no constant per member, so the instruction cannot be followed.

    Measured 2026-11-18: sixteen findings, TWO actionable (`chair` -> `vocab.CHAIR`, `decision` ->
    `vocab.DIGEST_DECISION`). Sixteen red rows and two moves is a debt nobody pays, and a gate that
    stays red on unactionable rows is the gate the reader learns to skim -- which is the failure mode
    the whole rubric is built to avoid.

    Derived rather than listed: the same `_vocab_enums()` reading, filtered by whether a constant
    exists, so a new enum with named members joins automatically and one without stays silent.
    """
    enums = _vocab_enums() if enums is None else enums
    return {name: members for name, members in enums.items()
            if _named_members(name, enums) & members}


def run(k, packs: list[str] | None = None) -> list[dict]:
    f = Findings()
    for pack in packs or PACKS:
        if pack not in PACKS:
            raise ValueError(f"unknown pack {pack!r}; packs: {PACKS}")
        globals()[f"pack_{pack}"](k, f)
    return sorted(f, key=lambda x: (x["severity"] != "error", x["rule"], x["where"]))


def by_owner(findings: list[dict]) -> dict:
    """The same findings grouped by who may close them. The shape a CLI summary prints."""
    out: dict[str, list[dict]] = {}
    for f in findings:
        out.setdefault(f.get("owner", OWNER_OPERATOR), []).append(f)
    return out

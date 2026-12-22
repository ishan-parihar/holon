"""`holon` parser and dispatch.

Split from holon/cli.py on 2026-12-04 (plan row W1-3). This module owns
argparse construction and the `main` entry point; the command implementations
live in the domain modules beside it and register into one REGISTRY that
`_core` holds. `_FILES` stays here because `main` is the only writer of it
(the broker's request files) and `_core._read` reads it.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from holon import __version__
from holon.core import vocab
from holon.core.paths import Home, HomeNotSet

import holon.cli._core as _core
from holon.cli._core import (ARG_META, FORBIDDEN, NOTHING, Command, GLOBAL_ARGS, REGISTRY,
                            UsageError, _admit_command, _out)

# ── parser and dispatch ───────────────────────────────────────────────────
def _global_parent() -> argparse.ArgumentParser:
    """The global flags, repeatable after the subcommand.

    They were root-only, so `holon schedule list --json` was a USAGE ERROR (exit 2) and only
    `holon --json schedule list` worked — a form nothing documented and no agent guessed. The
    flags an agent reaches for are exactly the ones it puts last.

    `default=SUPPRESS` on every copy is the load-bearing part: a subparser's default is written
    into the namespace when the flag is absent, so without SUPPRESS a subcommand would silently
    reset a `--json` given BEFORE it. `main` fills the real defaults afterwards.
    """
    g = argparse.ArgumentParser(add_help=False)
    for a, kw in GLOBAL_ARGS:
        g.add_argument(*a, **kw)
    return g

def _meaningful_default(d) -> bool:
    """Whether a default is worth printing. `None`, `False`, `""` and SUPPRESS are argparse's own
    "nothing here" values: printing them says only that the flag exists."""
    return not (d is None or d is False or d == "" or d is argparse.SUPPRESS)

class _DefaultsFormatter(argparse.HelpFormatter):
    """Print an argument's default when it has one, and only when it changes the answer.

    `ArgumentDefaultsHelpFormatter` appends `(default: None)` to every optional and
    `(default: False)` to every flag — 355 lines of noise to carry the dozen defaults a caller
    actually needs. A default is worth printing only when omitting the flag yields something the
    caller did not ask for. Measured: `holon skill show --help` printed the positional as bare
    `file` while the manifest carried `"default": "SKILL.md"` — the text projection lost a default
    the JSON had, so a caller who omitted `file` got a file it never named.
    """

    def _get_help_string(self, action):
        text = super()._get_help_string(action)
        if not text or not _meaningful_default(action.default) or "default" in text:
            return text
        return f"{text} (default: {action.default})"

def _group_help(key: tuple) -> str:
    """A group's one-line help: what it is, and what is inside it.

    A group parser was built with `help=f"{key[-1]} commands"` and no description, so
    `holon kb --help` rendered `blueprint   blueprint commands` — indistinguishable from a leaf that
    does something called "blueprint commands". The three commands under it (`draft`, `check`,
    `promote`) sit at depth 3, reachable only by a caller who guesses `blueprint` is a group at all.
    Naming the children in the line that names the group closes that: the choice list is where the
    reader already is.

    **AND A NESTED GROUP IS A CHILD TOO.** The first version listed only the leaf commands directly
    under the key, so `holon kb --help` printed `kb commands: seed, list, run` while its own choice
    list read `{seed,list,run,blueprint}` — two lines of one help output disagreeing, and the line
    written to be authoritative the one that omitted `blueprint`. Measured 2026-11-16: `kb` is the
    only group with a subgroup, and it is exactly the shape the paragraph above exists to fix, one
    level down. A nested group is named AND marked, because listing it among leaves would still let
    a reader take it for a command that does something rather than a door.
    """
    kids = list(dict.fromkeys(
        c.path[len(key)] for c in REGISTRY
        if len(c.path) > len(key) and c.path[:len(key)] == key))
    groups = {c.path[:i] for c in REGISTRY for i in range(1, len(c.path))}
    nested = {g[len(key)] for g in groups if len(g) == len(key) + 1 and g[:len(key)] == key}
    named = [f"{k} (group)" if k in nested else k for k in kids]
    return f"{key[-1]} commands: {', '.join(named)}" if named else f"{key[-1]} commands"

# ── task-oriented root `--help` ───────────────────────────────────────────
# The root help was one flat block: a 75-token usage line and every family
# listed in registration order, 185 lines a cold agent had to scan top to
# bottom to find the one verb it needed. The grouping below is the SAME
# registry read by task: a family appears under exactly one heading, the
# heading is the task, and the line under it is the door and what is behind
# it. `test_command_catalogue` pins that every top-level family lands in
# exactly one group, so a new command cannot ship ungrouped.
HELP_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Execution & Work", (
        "task", "plan", "approval", "claim", "submit", "run", "run-script", "verify",
        "dispatch", "dispatches", "tick", "schedule", "operation",
        "post-execute", "classify", "window", "objective", "smoke", "process",
        "brief", "enter")),
    ("Org & People", (
        "org", "dept", "venture", "hr", "emp", "intake", "graph", "workspace")),
    ("Comms & the Chair", (
        "msg", "topic", "status", "digest", "chair-channels", "chair-check",
        "whoami", "board")),
    ("Capabilities, Skills & Plugins", (
        "skill", "plugin", "cap", "capability", "playbook", "law", "charter",
        "bylaws", "variation", "dream", "recall", "memory", "manifest",
        "census", "lifecycle", "evolve")),
    ("Supervisor & Automations", (
        "supervisor", "service", "automation", "adapter", "broker", "isolation",
        "watchdog", "harness", "janitor")),
    ("Integrity, Doctor & Merge Audit", (
        "doctor", "lint", "admit", "audit", "merge-audit", "queues", "events",
        "metrics", "incident", "guards", "scope", "route", "drivers",
        "policy", "trace", "observe", "ux", "permit")),
    ("Setup & Reference", (
        "init", "config", "contract", "migrate", "mcp", "ad", "kb", "help",
        "guide", "backup", "backup-r2", "restore", "gc", "keys", "web")),
)


def _family_line(name: str) -> str:
    """One scannable line for a top-level family: the door, then what is behind it.

    A family of one command carries that command's help; a family of many carries
    its subcommand NAMES, where the names are the answer and a help paragraph is
    not. The shape is `_compact_manifest`'s, reused so `holon --help` and
    `holon help` never disagree about what a family holds.
    """
    kids = sorted((c for c in REGISTRY if len(c.path) > 1 and c.path[0] == name),
                  key=lambda c: (len(c.path), c.path))
    direct = [c for c in kids if len(c.path) == 2]
    if not kids:
        leaf = next((c for c in REGISTRY if c.path == (name,)), None)
        return f"  {name:<14} {(leaf.help if leaf else '')[:74]}"
    subs = [c.path[1] for c in direct]
    nested = sorted({c.path[1] for c in kids if len(c.path) > 2 and c.path[1] not in subs})
    shown = subs + [f"{n} (group)" for n in nested]
    return f"  {name:<14} " + ", ".join(shown)


def grouped_help() -> str:
    """The root `--help` body: task-oriented groups over the whole registry."""
    lines = [
        "Holon: an agentic OS that runs as an organization.",
        "",
        "usage: holon [global flags] <group> <command> [options]",
        "       holon <command> --help     one command's options",
        "       holon guide                a compact cold-start orientation",
        "",
    ]
    for title, families in HELP_GROUPS:
        lines.append(title)
        for name in families:
            lines.append(_family_line(name))
        lines.append("")
    n = len(REGISTRY)
    lines.append(f"{n} commands in {len(HELP_GROUPS)} groups; full schema: holon help --json")
    return "\n".join(lines)


class _RootParser(argparse.ArgumentParser):
    """The root parser, whose `--help` is the task-oriented grouped index.

    Only the ROOT parser is this class; every subcommand keeps argparse's own
    per-command help (`holon <cmd> --help`), which `_DefaultsFormatter` already
    renders. `print_help` calls `self.format_help()`, so overriding it here
    changes `holon --help` and `-h` without touching usage errors (those go
    through `format_usage`, unchanged).
    """

    def format_help(self) -> str:  # noqa: D401 - argparse signature
        return grouped_help()


# The universal shard selector (Wave-3 C-05). It is NOT in GLOBAL_ARGS: a dozen
# commands already own `--scope` for their own semantics (`permit propose`,
# `lint`, `approval triage`, `tick --shard`, ...) and a parent-declared flag
# would collide with every one of them. Instead each parser that does not
# already claim the spelling gets it injected below, writing `target_scope` —
# a dest no command-owned `scope`/`shard` argument can shadow.
_SCOPE_ARG = ("--scope", "--shard")


def _scope_arg_kwargs() -> dict:
    return {"dest": "target_scope", "default": argparse.SUPPRESS, "metavar": "SCOPE",
            "help": "shard this command runs against: holding (default), "
                    "venture:<slug>, service:<slug>, or plugin:<slug>"}


def _owns_scope_flag(c: Command) -> set[str]:
    """The `--scope`/`--shard` spellings a command declares for itself."""
    return {o for a, _kw in c.args for o in a} & set(_SCOPE_ARG)


def build_parser() -> argparse.ArgumentParser:
    p = _RootParser(prog="holon", description="Holon: an agentic OS that runs as an organization",
                    formatter_class=_DefaultsFormatter)
    # the globals, ONE declaration, from GLOBAL_ARGS -- the same tuple `_global_parent()` builds
    # its repeat-after-the-subcommand copies from and the manifest reads its reference from. The
    # root used to re-declare `--home/--token/--json` by hand, so a flag added for the parents
    # (like `--compact`, 2026-12-02) parsed after a subcommand and was a USAGE ERROR before it.
    for a, kw in GLOBAL_ARGS:
        p.add_argument(*a, **kw)
    p.add_argument(*_SCOPE_ARG, **_scope_arg_kwargs())
    # The read-only door the distribution's own trust-boundary instruction has named since
    # 2026-10-24. `Kernel(readonly=True)` has existed and been mutation-verified since that
    # audit; what never existed was a way to reach it from the command line, so the
    # instruction "read live state only with `mode=ro`" sent every agent down the write path
    # instead -- which is what a probe of this distribution did to itself.
    # `--version` is the one root-only flag: it exits during parsing, so no command uses it.
    p.add_argument("--version", action="version", version=f"holon {__version__}")
    root = p.add_subparsers(dest="cmd", required=True, parser_class=argparse.ArgumentParser)
    groups: dict[tuple, argparse._SubParsersAction] = {(): root}
    for c in REGISTRY:
        parent = groups[()]
        for i in range(len(c.path) - 1):
            key = c.path[: i + 1]
            if key not in groups:
                gp = groups[key[:-1]].add_parser(key[-1], help=_group_help(key),
                                                 description=_group_help(key),
                                                 formatter_class=_DefaultsFormatter,
                                                 parents=[_global_parent()])
                gp.add_argument(*_SCOPE_ARG, **_scope_arg_kwargs())
                groups[key] = gp.add_subparsers(dest="_".join(key) + "_cmd", required=True)
            parent = groups[key]
        sp = parent.add_parser(c.path[-1], help=c.help, description=c.help,
                               formatter_class=_DefaultsFormatter, parents=[_global_parent()])
        for a, kw in c.args:
            # the registry's own metadata (`path`, `shell`) is for the manifest, not for argparse
            kw = {k: v for k, v in kw.items() if k not in ARG_META}
            # argparse formats a help string only for an action that has one, so an argument declared
            # with a default and no help is silent in `--help` however good the formatter is. State
            # the default here, where the argument is declared: it is the one thing a caller cannot
            # infer from the flag's name.
            if not kw.get("help") and _meaningful_default(kw.get("default")):
                kw["help"] = f"default: {kw['default']}"
            sp.add_argument(*a, **kw)
        owned = _owns_scope_flag(c)
        missing = [o for o in _SCOPE_ARG if o not in owned]
        if missing:
            sp.add_argument(*missing, **_scope_arg_kwargs())
        sp.set_defaults(_command=c)
    return p

def _allowed(cmd: Command, principal) -> bool:
    if principal.kind == "chair":
        return True
    if cmd.actor == "any":
        return True
    if cmd.actor == "intake":
        # G4: an intake key reaches exactly the commands that file work, and nothing else.
        # It is never the Chair, so it can never approve, decide or read the Chair's
        # surfaces. The Chair reaches it too, because the Chair can do anything.
        return principal.kind == "intake" and cmd.path == ("task", "add")
    if cmd.actor == "hod":
        # A department head acting inside the department they head. The CLASS is admitted here and
        # the SCOPE is decided in `Org` (`_require_department`, which every mutator calls), because
        # a CLI is one entry point and `Org` is the only one that can see every caller. Law:
        # "a grant of authority checked at the edge is a grant the next entry point forgets".
        return principal.kind == "employee"
    return cmd.actor == "employee" and principal.kind == "employee"

def _positional_flags(argv: list[str]) -> list[str]:
    """Rewrite `--name value` to a bare value where the target command names `name` as a positional.

    **Why this exists (measured 2026-10-21).** `holon_dept_roles` publishes `slug` as the property an
    argument carries, and a runtime builds `--slug` from that name — which is the name the kernel
    itself published. The CLI, which takes `slug` positionally, answers
    `holon: error: unrecognized arguments: --slug`, and a real body burned calls on that usage dump
    before it gave up on the tool.

    The kernel cannot dictate which runtime reads the `"positional": true` marker `mcp.tools()`
    sets (H-14), and argparse cannot register a positional's own name as an alias for it. So the
    name the kernel publishes is the name the kernel accepts: a `--name` that matches a positional
    of the command being invoked is rewritten to the bare form, and everything else — a real
    option, an unknown flag that must keep failing — is left untouched.
    """
    if not argv:
        return argv
    # which command is being invoked: the longest prefix of REGISTRY paths that matches the words
    words = [w for w in argv if not w.startswith("-")]
    cmd = None
    for c in sorted(REGISTRY, key=lambda c: -len(c.path)):
        if tuple(words[: len(c.path)]) == c.path:
            cmd = c
            break
    if cmd is None:
        return argv
    positionals = {a[0] for a, kw in cmd.args if a and not a[0].startswith("-")}
    if not positionals:
        return argv
    out, i = [], 0
    while i < len(argv):
        w = argv[i]
        if w.startswith("--") and w[2:].replace("-", "_") in {p.replace("-", "_") for p in positionals}:
            # drop the flag, keep the value: `["--slug", "eng"]` becomes `["eng"]`
            i += 1
            if i < len(argv) and not argv[i].startswith("-"):
                out.append(argv[i])
                i += 1
            continue
        out.append(w)
        i += 1
    return out

def _parse(argv: list[str]):
    """`parse_args`, with the JSON contract kept on the usage-error path.

    Every usage error -- a bad enum, a missing positional, an unknown flag, an unknown subcommand
    -- exits 2 through argparse, which writes prose to stderr and NOTHING to stdout. A caller that
    asked for `--json` and parses stdout therefore got an empty string for the entire error class,
    and had to know to fall back to reading prose. Measured: `--json status --bogus` -> exit 2,
    stdout empty.

    `--json` is read from the raw argv rather than the namespace because `error()` fires before
    parsing completes -- which is the whole reason stdout was empty. The prose still goes to stderr
    unchanged: a caller that did not ask for JSON sees exactly what it saw before, and a caller that
    did gets the same sentence as a `"message"` field beside it.
    """
    err = io.StringIO()
    try:
        with contextlib.redirect_stderr(err):
            return build_parser().parse_args(argv)
    except SystemExit as e:
        text = err.getvalue()
        if e.code == 2 and "--json" in argv:
            print(json.dumps({"error": "usage", "message": text.strip()}, indent=2))
        elif text:
            sys.stderr.write(text)
        raise

# The one next-command hint per exception family, for refusals that carry no structured
# envelope. Deliberately tiny: a hint that is wrong is worse than none, so only families
# whose remedy is uniform are listed.
_REFUSAL_HINT = {
    "TransitionError": "holon status --json  # see what state the work is actually in",
    "NotFound": "holon queues  # the read-only depth view: what is waiting and where",
    "AdmitError": "holon admit <path> --json  # the full repair envelope",
}

_OBSERVE_VALUE_FLAGS = {"--home", "--token", "--mode", "--command-id", "--supersedes",
                        "--scope", "--shard"}


def _observe_summary_default(argv: list[str]) -> list[str]:
    """`holon observe` with no sub-view IS the summary view.

    argparse cannot hold a leaf parser and a subparser group under one name, so the registry
    declares `observe summary` and this rewrite supplies the default: a bare `observe` (or one
    followed only by flags) becomes `observe summary`. The scan skips the global flags — and the
    values of the ones that take one — so `observe` is matched only in COMMAND position: a title
    or intent that happens to read "observe" is somebody's argument, not the dashboard.
    """
    i = 0
    while i < len(argv):
        w = argv[i]
        if w in _OBSERVE_VALUE_FLAGS:
            i += 2
            continue
        if w.startswith("-"):
            i += 1
            continue
        break
    if i >= len(argv) or argv[i] != "observe":
        return argv
    nxt = argv[i + 1] if i + 1 < len(argv) else None
    if nxt is None or nxt.startswith("-"):
        return argv[: i + 1] + ["summary"] + argv[i + 1:]
    return argv


def _resolve_cli_scope(home: Home, scope: str | None) -> tuple[Path | None, str | None]:
    """Map `--scope`/`--shard` to `(work_db_path, shard_id)`; `(None, None)` = default.

    `holding` (or no flag) returns the default path so legacy_single and
    multi_repo behave exactly as before. Any other scope must name a shard the
    topology actually knows — registry file, repo dir, or existing DB — and
    fails closed with exit 2 listing the valid scopes otherwise.
    """
    s = (scope or "").strip()
    if not s or s == "holding":
        return None, None
    kind, sep, slug = s.partition(":")
    if not sep or kind not in ("venture", "service", "plugin") or not slug.strip():
        raise UsageError(
            f"--scope must be `holding`, `venture:<slug>`, `service:<slug>` or "
            f"`plugin:<slug>` (got {scope!r})")
    from holon.core.topology import TopologyPaths, known_scopes, layout_mode, validate_slug
    try:
        slug = validate_slug(slug.strip())
    except ValueError as e:
        raise UsageError(str(e)) from e
    if layout_mode(home.root) != "multi_repo":
        raise UsageError(
            f"--scope `{s}` needs a multi_repo workspace "
            "(holding/ + ventures|services|plugins); this home is legacy_single")
    canonical = f"{kind}:{slug}"
    all_known = known_scopes(home.root)
    if canonical not in all_known:
        known = sorted(all_known - {"holding"})
        raise UsageError(
            f"unknown scope `{s}`; valid scopes: holding"
            + (f", {', '.join(known)}" if known else ""))
    tp = TopologyPaths(home.root)
    db = {"venture": tp.venture_db, "service": tp.service_db,
          "plugin": tp.plugin_db}[kind](slug)
    return db, canonical


def main(argv: list[str] | None = None, broker: dict | None = None) -> int:
    """`broker`: set by the broker (isolation.py) for an agent's request: who it is comes only from its
    token or key, only agent commands run, and file arguments come from the request."""
    from holon.execution.security import AuthError
    from holon.planes.runtime_wiring import install_plane_hooks
    install_plane_hooks()
    argv = _positional_flags(list(argv) if argv is not None else list(sys.argv[1:]))
    argv = _observe_summary_default(argv)
    args = _parse(argv)
    # The globals are repeatable after the subcommand (`_global_parent`), and they carry
    # `SUPPRESS` so a subparser never resets a flag given before it. The root parser still owns
    # the real defaults, so an absent flag is filled here rather than at each reader.
    for _k, _v in (("home", None), ("token", None), ("json", False), ("mode", "rw"),
                    ("compact", False), ("target_scope", None)):
        if not hasattr(args, _k):
            setattr(args, _k, _v)
    cmd: Command = args._command
    if broker is None:
        from holon.execution.workspace import nested_start_blocked
        refusal = nested_start_blocked(" ".join(cmd.path))
        if refusal:
            print(f"holon: {refusal}", file=sys.stderr)
            return FORBIDDEN
    if broker is None and os.environ.get("HOLON_BROKER"):  # an agent under isolation: the broker decides
        if cmd.path == ("mcp",):
            from holon import mcp
            mcp.serve()
            return 0
        from holon.execution import isolation
        return isolation.forward(list(sys.argv[1:] if argv is None else argv), os.environ["HOLON_BROKER"])
    if broker is not None:
        # the same derived fence the MCP server publishes: a second hand-maintained list here is
        # how `task list` reached the broker through BROKER_EXTRA while being absent from
        # AGENT_COMMANDS — one rule, two lists, and a body that could not claim what it could see.
        from holon.mcp import agent_commands
        if tuple(cmd.path) not in agent_commands():
            print(f"holon: `{' '.join(cmd.path)}` is not available to agents", file=sys.stderr)
            return FORBIDDEN
        # `_core._FILES`, not a local: `_read` lives in `_core` and consults ITS module
        # global. Binding the name here rebound only this module's import, so under the
        # broker `_read` saw `_FILES is None` and read the broker's own filesystem --
        # the "only what the client sent" fence was dead after the cli split (measured
        # 2026-12-04: `msg send org @/path` exited 0 with files={} instead of 4).
        _core._FILES = broker.get("files") or {}
    # `help` is the registry, not the instance: it answers with no home configured, which is
    # exactly when an agent needs it. Measured: `holon help` with no home and no $HOLON_HOME
    # exited 2 ("HOLON_HOME is not set"), so the one command that describes the surface was
    # unreadable before `holon init` -- and `--home <any dir>` was the undocumented workaround.
    # Nothing else here is special-cased: every other command needs an instance to answer.
    if cmd.path in (("help",), ("guide",)):
        cmd.fn(args, None)
        return 0
    k = None
    try:
        from holon.execution.service import Kernel
        home = Home.resolve(args.home)
        # `--mode ro`: open the instance's databases read-only. This is the door AGENTS.md has
        # named in its own audit instructions since 2026-10-24, and until now it named nothing:
        # `readonly=True` existed on the Kernel, was mutation-verified, and was reachable from
        # no command, so every agent told to "read live state only with `mode=ro`" opened the
        # write side and took the migration path. Under `ro`, a command that must write is
        # refused by name (law 8's own `mutates` declaration is the basis) rather than failing
        # part-way inside sqlite, which is the honest contract: the reader learns its seat.
        explicit_ro = getattr(args, "mode", "rw") == "ro"
        ro = explicit_ro or getattr(cmd, "readonly", False)
        if ro and cmd.mutates:
            print(f"holon: `{' '.join(cmd.path)}` writes, so it is refused in read-only mode "
                  "(`--mode ro`); drop the flag to run it", file=sys.stderr)
            return FORBIDDEN
        # Pure filesystem read-only commands (Phase 3 objective graph & Phase 4 permits) must
        # NEVER create or open instance SQLite databases when reading a multi-repo workspace.
        _no_kernel_ro = cmd.path in {
            ("graph", "validate"),
            ("graph", "tree"),
            ("graph", "qa"),
            ("permit", "status"),
            ("permit", "audit"),
            ("permit", "queue"),
            ("evolve", "status"),
            ("evolve", "due"),
            ("evolve", "brief"),
            ("evolve", "incidents"),
            ("evolve", "crystallize"),
            ("evolve", "kernel-gate"),
            ("board", "list"),
            ("board", "show"),
            ("board", "prompt"),
            ("janitor", "scan"),
            ("brief",),
            ("enter",),
            ("harness", "status"),
        } or (
            cmd.path == ("graph", "check-adr") and not getattr(args, "fix", False)
        ) or (
            cmd.path == ("permit", "verify")
            and not getattr(args, "enqueue", False)
            and not getattr(args, "consume", False)
        )
        if _no_kernel_ro and broker is None and cmd.actor == "any":
            from types import SimpleNamespace
            args.principal = None
            return cmd.fn(args, SimpleNamespace(home=home)) or 0
        from holon.core.topology import TopologyPaths as _TopologyPaths, layout_mode as _layout_mode
        _is_multi = _layout_mode(home.root) == "multi_repo"
        _holding_db = _TopologyPaths(home.root).holding_db
        _use_holding = False
        if _is_multi:
            if _holding_db.exists():
                try:
                    _tc = sqlite3.connect(f"file:{_holding_db.resolve()}?mode=ro", uri=True, timeout=2.0)
                    _has_mig = _tc.execute(
                        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_migrations'"
                    ).fetchone() is not None
                    _tc.close()
                    _use_holding = _has_mig
                except sqlite3.Error:
                    _use_holding = True
            else:
                _use_holding = not home.work_db.exists()
        _effective_work_db = _holding_db if _use_holding else home.work_db
        # `--scope/--shard`: retarget the Kernel at another shard's work DB. The
        # flag resolves BEFORE the read-only fallback below so `--mode ro`
        # opens the TARGET shard read-only, never the holding one by accident.
        # HOLON_SCOPE is the same selector carried in a scoped run's environment
        # (drivers.run_env stamps it from brief["shard"]): without it a body's
        # `holon`/`holon_submit` resolves its run token against holding only and
        # is refused `run token is unknown or its run has ended`. An explicit
        # flag wins, and a command that owns `--scope` for its own semantics
        # (`permit propose`) keeps it — the env never retargets those.
        _scope_arg = args.target_scope
        if not _scope_arg and not _owns_scope_flag(cmd):
            _scope_arg = os.environ.get("HOLON_SCOPE") or None
        _scope_db, _scope_shard = _resolve_cli_scope(home, _scope_arg)
        if _scope_db is not None:
            _effective_work_db = _scope_db
            _kernel_db_arg: Path | None = _scope_db
            _kernel_shard: str | None = _scope_shard
        else:
            _kernel_db_arg = _effective_work_db if _use_holding else None
            _kernel_shard = "holding" if _use_holding else None
        if ro and not explicit_ro and cmd.readonly \
                and not (_effective_work_db.exists() and home.memory_db.exists()):
            # A DECLARED read-only command on a home with no databases has nothing to protect
            # and no schema to answer from: `mode=ro` cannot even open a file that does not
            # exist. It takes the writable path every first command takes (ensure + migrate) —
            # which is also what `lint --strict` on a scratch home has always done. An explicit
            # `--mode ro` keeps the strict contract: a probe that cannot open its victim fails
            # loudly rather than being brought into being.
            ro = False
        # THE RECOVERY COMMAND MUST BE ABLE TO OPEN ITS OWN VICTIM. `cmd_migrate` is handed a Kernel
        # like every other verb, and the Kernel's schema gate raises on a database with a pending
        # migration -- so `holon migrate` refused on exactly the state it exists to clear, naming
        # itself in its own refusal, and no test in the suite ran the command to find out.
        # One verb, one flag, and the flag is derived from the command path rather than trustable.
        allow_behind = getattr(cmd, "path", None) == ("migrate",)
        if cmd.path == ("supervisor", "run") and not ro:
            # Phase 24A: `supervisor run` is the one entrypoint that opens the WHOLE
            # shard fleet (its Kernel plus the KernelPool fan-out), so it is where a
            # behind shard used to kill the process before a single child launched —
            # measured live twice on 2026-12-22 (0050, 0051): SchemaBehind → exit 1 →
            # Restart=always crash-loop. The guard snapshots each behind shard to
            # var/backups/pre-migrate/<ts>/, migrates it, quick-checks it, and on any
            # failure refuses the start (one db_migrate_failed record, non-zero exit)
            # instead of looping. R7 is untouched: every OTHER path still refuses.
            from holon.execution import premigrate
            _pre = premigrate.ensure(home)
            if not _pre.get("ok", True):
                print(f"holon: supervisor start refused — pre-start migration failed on "
                      f"{_pre.get('shard', '?')}: {_pre.get('error')}", file=sys.stderr)
                print("holon: next: inspect var/backups/pre-migrate/ and run `holon migrate`",
                      file=sys.stderr)
                return 1
        k = Kernel(
            home,
            actor="anonymous",
            readonly=ro,
            allow_behind=allow_behind,
            work_db_path=_kernel_db_arg,
            shard_id=_kernel_shard,
        )
        principal = k.auth.agent_principal(broker.get("token"), broker.get("key")) if broker is not None \
            else k.auth.principal(args.token)
        if principal.kind == "anonymous" and getattr(args, "intake_key", None):
            # G4: an intake key is its own kind of credential — scoped to one department,
            # one grade floor, one set of task classes, and never the Chair.
            try:
                principal = k.auth.intake_principal(args.intake_key)
            except Exception as e:
                print(f"holon: not allowed: {e}", file=sys.stderr)
                return FORBIDDEN
        if principal.legacy and cmd.mutates and cmd.path != ("init",) and principal.kind != "intake":
            # open mode (no Chair key): the CLI acts as the Chair, and mutating commands
            # warn. An intake key is not the Chair and is scoped, so it does not warn —
            # it is exactly the credential the Chair configured.
            print("holon: authentication is not configured (open mode); run `holon init` to create the Chair key",
                  file=sys.stderr)
        if not _allowed(cmd, principal):
            print(f"holon: `{' '.join(cmd.path)}` is for the {cmd.actor} actor class (you are {principal.kind})",
                  file=sys.stderr)
            return FORBIDDEN
        args.principal = principal
        # The actor is patched onto the kernel's capabilities by walking them, not by naming them:
        # the hand-list this replaced (`k.work.actor`, `k.org.actor`, `k.schedules.work.actor`) is
        # the same defect family as the broker's `BROKER_EXTRA` — a capability added later is
        # silently missed, and a missed actor is `anonymous` in the trail. Measured 2026-10-31:
        # `holon audit attest` recorded its act under `anonymous` while its own output said
        # "under the Chair key", and only the live run caught it. A capability with no `actor`
        # attribute is left alone, so this walk is safe for the ones that never had one.
        for cap in (k.work, k.org, k.schedules, k.audit, k.schedules.work):
            if hasattr(cap, "actor"):
                cap.actor = principal.actor
        k.actor = principal.actor
        # The ledger is consulted AFTER the actor and mode fences and BEFORE the side effect.
        # Both orders matter: a refused caller must not burn an id, and the id must be committed
        # before the write it names (the ledger's at-most-once rule) so a crash cannot replay it.
        if getattr(args, "command_id", None) and cmd.mutates:
            reason = _admit_command(args, k, cmd, "broker" if broker is not None else "cli")
            if reason is not None:
                # The refusal carries the action that clears it, adjoining the reason rather than
                # replacing it: the exit-code decision below is written against the bare enum, and a
                # retryer that is told only `expired` re-sends the same stale intent. W2-3.
                detail = k.command_ledger.refusal_detail(reason)
                _out(args, {"command": " ".join(cmd.path), "command_id": args.command_id,
                            "applied": False, "reason": reason,
                            "remediation": detail.get("remediation", ""),
                            "suggested_command": detail.get("suggested_command", "")},
                     f"{args.command_id}: {reason}; nothing ran"
                     + (f"; {detail['remediation']}" if detail.get("remediation") else ""))
                return 0 if reason in ("duplicate", "superseded") else 1
        return cmd.fn(args, k) or 0
    except HomeNotSet as e:
        print(f"holon: {e}", file=sys.stderr)
        return 2
    except UsageError as e:
        # FIRST, ahead of the `(LookupError, ValueError, ...)` bucket below: a usage error is a
        # statement about the argv, and answering it as a failure sends the caller to the wrong
        # half of the contract. Same JSON shape as argparse's own usage errors (`_parse`), so the
        # one class has one answer however it was raised.
        if getattr(args, "json", False):
            print(json.dumps({"error": "usage", "message": str(e)}))
        else:
            print(f"holon: {e}", file=sys.stderr)
            print("holon: error: the invocation was wrong; nothing ran", file=sys.stderr)
        return 2
    except (PermissionError, AuthError) as e:
        print(f"holon: not allowed: {e}", file=sys.stderr)
        return FORBIDDEN
    except (LookupError, ValueError, RuntimeError, OSError) as e:
        # CONSTRAINT-AS-CONTEXT (hardening wave B): an exception carrying `.findings` (the
        # admission gate's AdmitError, and any future structured refusal) emits its repair
        # envelope, not just a sentence — a small agent that caused the refusal can fix it
        # from the payload alone: error_code, file:line, invariant, fix steps, next command.
        findings = getattr(e, "findings", None)
        if findings:
            from holon.integrity.admit import envelope as _envelope
            env = _envelope(findings)
            env["error"] = type(e).__name__
            env["message"] = str(e)
            if args.json:
                print(json.dumps(env, indent=2, default=str))
            else:
                print(f"holon: {env['error_code']}: {env['message']}", file=sys.stderr)
                for step in env.get("exact_fix_steps") or []:
                    print(f"  fix: {step}", file=sys.stderr)
                if env.get("copy_paste_command"):
                    print(f"  run: {env['copy_paste_command']}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps({"error": type(e).__name__, "message": str(e)}))
        else:
            print(f"holon: {type(e).__name__}: {e}", file=sys.stderr)
            # ACTIONABLE NEXT STEP (wave B): a bare exception name tells a naive agent
            # nothing it can act on. Every refusal names the command that answers the
            # question it actually has — status for "did it land", doctor for "is the
            # instance healthy", admit for "will this be accepted".
            hint = _REFUSAL_HINT.get(type(e).__name__)
            if hint:
                print(f"holon: next: {hint}", file=sys.stderr)
        return 1
    except sqlite3.Error as e:
        # A database error is an answer, not a crash. Measured live 2026-11-06: an isolated body
        # asked the broker for `recall`, the broker's kernel held a read-only connection, and the
        # sensor row raised `sqlite3.OperationalError` — which no clause above caught, so it
        # escaped the CLI, escaped the broker's request handler, and ended the broker: the one
        # door every isolated body has, closed by one body's read.
        if args.json:
            print(json.dumps({"error": type(e).__name__, "message": str(e)}))
        else:
            print(f"holon: {type(e).__name__}: {e}", file=sys.stderr)
            print("holon: next: holon doctor --json  # a database error is instance state; "
                  "doctor names which check owns it", file=sys.stderr)
        return 1
    finally:
        _core._FILES = None
        if k is not None:
            k.close()


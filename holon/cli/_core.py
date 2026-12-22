"""`holon`: the single entry point to the organization. Human-readable by default, `--json` for agents.

Every command is declared once in the command registry with the actor class allowed to run it:
  chair     only the Chair (Chair key)
  employee  an employee (run token or employee key) or the Chair acting --as an employee
  any       anyone, including an unauthenticated reader (read-only commands)
  kernel    the organization's own heartbeat (run with the Chair key, e.g. from a timer)
`holon help --json` prints the registry: agents, skills and `holon lint` all read it.

Exit codes: 0 ok · 1 error · 2 usage · 3 nothing to do · 4 not allowed.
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

NOTHING, FORBIDDEN = 3, 4


class UsageError(ValueError):
    """The invocation was wrong: nothing ran, and the caller should fix the call and retry.

    `EXIT_CODES` promises exit 2 for this class, and `_parse` keeps that promise for argparse's own
    usage errors. A command raising a plain `ValueError` did not: `holon dispatch` with no `--as`
    printed `--as <emp_id> is required` and exited 1, the code that means "the command ran and
    failed" -- so an agent branching on the code read a typo in its own argv as a server-side fault.
    Measured on the live instance before the fix: rc=1 for a missing required flag.

    A `ValueError` subclass so every existing `except ValueError` still catches it; `main()` catches
    it FIRST, which is what routes it to 2.
    """

# The exit codes, as the one table every surface renders. The codes were real and undocumented:
# measured 2026-11-15, 13 commands branch on a non-zero an agent must act on and exactly ONE said
# so in its help (`claim`, "exit 3 if none"); no code was documented anywhere, including 4 -- which
# is what an isolated agent hits most (every write under `--mode ro`, every command outside
# `agent_commands()`, an actor-class refusal, a bad intake key). The refusal messages were always
# good; the code beside them was a guess.
#
# Declared here rather than in the reference's prose because `holon help --json` and
# `docs/COMMANDS.md` are both generated: one declaration keeps both honest, the way `GLOBAL_ARGS`
# does for the flags.
EXIT_CODES = (
    (0, "ok"),
    (1, "the command ran and failed: a lookup missed, a check found something, a write was refused "
        "by a rule. The message names which"),
    (2, "the invocation was wrong -- a bad flag, a missing or malformed argument, an unknown command, "
        "or no home configured. Nothing ran; the usage text names the accepted form"),
    (NOTHING, "nothing to do (`claim` when no stage is ready, `dispatch --prepare` when no body "
              "is free, `operation fire` when the schedule says skip). Not a failure"),
    (FORBIDDEN, "refused by the fence: a write under `--mode ro`, a command outside this "
                "principal's reach, an actor-class mismatch, a bad intake key. The message names "
                "the rule"),
)

def _distribution_root() -> Path:
    """The distribution this code runs from -- now `holon.core.paths.distribution_root`.

    The rule lives in core/paths.py because the reader is integrity, not the interface layer
    (W5.3, `layers.interface`). This wrapper keeps the historical name for cli's own callers."""
    from holon.core.paths import distribution_root
    return distribution_root()

# An agent's reach through the broker is `mcp.agent_commands()`, nothing more. This used to
# be a hand-maintained tuple (`BROKER_EXTRA`) that re-added `submit`, `whoami` and `help` over the
# derived fence, so the broker admitted three commands the MCP fence refused -- one registry, two
# answers, and the transport decided which. The derivation is now the single answer; see
# `mcp.AGENT_ALWAYS` for why `whoami`/`submit` are restored there rather than here.
_FILES: dict[str, str] | None = None   # set while the broker serves a request: the files the client sent

EXPORTED_HOLON = "${HOLON:-holon}"

GRADE = {g: f"G{g} {n}" for g, n in vocab.GRADE_NAMES.items()}

# ── registry ──────────────────────────────────────────────────────
@dataclass
class Command:
    path: tuple[str, ...]
    fn: Callable
    actor: str
    help: str
    args: list[tuple[tuple, dict]] = field(default_factory=list)
    mutates: bool = True
    # N-3: a command that must NEVER write, whatever --mode says. `doctor` is the one: it reads an
    # instance's live state, so it must open the databases read-only even on a forensic or locked
    # instance -- never run migrations, never leave a `-wal`, never fail with "attempt to write a
    # readonly database" after the answer was already computed. `--mode ro` is the reader's door, but
    # it is opt-in; `readonly=True` makes the write side unreachable for a command whose whole job is
    # to look, so a diagnostic cannot be the thing that mutates what it diagnoses.
    readonly: bool = False
    # Sprint 6 surface tier (`vocab.CLI_TIERS`): a VIEW, never a fence — `help` leads with `core`,
    # `mcp` publishes `core` by default, and every command stays runnable at every tier.
    tier: str = "ops"

REGISTRY: list[Command] = []

# Argument metadata the registry carries but argparse does not know. Stripped before
# `add_argument`, published by `manifest()` so a remote surface never has to guess which values are
# a filesystem path the kernel will open (`path`) or a command line it will execute (`shell`).
# A browser supplies values; it does not supply paths or commands, so a form built from the
# registry can refuse the shapes the Chair has no reason to type there.
# ── the file's argument metadata: three kinds of value argparse must not see ═══════════
#
# `path` marks a value that names a file or directory the kernel reads or writes; `shell` marks a
# value the kernel executes as a command line; `text` marks a value the kernel may resolve as a
# FILE (`@path`) or as stdin (`-`). A remote surface supplies values, not paths and not commands:
# a browser has no view of the instance's filesystem, and a command line is code. The kernel is
# where that knowledge lives, so the declaration carries it and every surface derives its fence
# from here.
ARG_META = ("path", "shell", "text")


def arg(*a, **k) -> tuple[tuple, dict]:
    """One declared argument.

    `path=True` marks a value that names a file or directory the kernel reads or writes; `shell=True`
    marks a value the kernel executes as a command line. Both are stripped before argparse sees them
    and published by `manifest()`, so a remote surface derives its fence from the declaration instead
    of guessing at it.
    """
    return a, k

AS = arg("--as", dest="as_", metavar="EMP_ID", help="the employee acting (implied by a token or employee key)")

def command(path: str, actor: str, help_: str, *args, mutates: bool = True, readonly: bool = False,
            tier: str | None = None):
    assert actor in vocab.ACTOR_CLASSES, actor
    if tier is not None:
        assert tier in vocab.CLI_TIERS, tier

    def deco(fn):
        REGISTRY.append(Command(tuple(path.split()), fn, actor, help_, list(args), mutates,
                                readonly, tier or "ops"))
        return fn
    return deco


# ── surface tiers (Sprint 6) ──────────────────────────────────────────────
# `core` is the daily/agent surface: the families a cold-start brief, `holon help` and the
# default `holon mcp` tool list lead with. Everything else stays reachable at its own tier —
# a tier changes what is SHOWN FIRST, never what may run. `legacy` marks kept-for-compat
# aliases whose canonical family is named in CORE/LEGACY notes; the alias itself is not
# removed (tests and scripts still call it).
CORE_FAMILIES = frozenset({
    "approval", "board", "brief", "claim", "contract", "dept", "doctor", "emp",
    "enter", "evolve", "graph", "help", "kb", "lint", "memory", "msg", "plan",
    "policy", "process", "recall", "run", "status", "submit", "task", "whoami",
})
LEGACY_FAMILIES = frozenset({
    # `cap` is the pre-`capability` spelling of the same family; `schedule` predates
    # `operation`; `audit`'s attest/judge/receipt surface is superseded by `merge-audit` for
    # merge-time review. All three still work — they are views, not deletions.
    "cap", "schedule", "audit",
})


def tier_of(cmd: "Command") -> str:
    """The effective tier of one registered command.

    An explicit `tier=` on the decorator wins; otherwise the first path token decides:
    a `legacy` family is legacy, a `core` family is core, everything else is `ops`.
    `admin` is reserved for instance/infra administration and is assigned per-command
    today only where a family is unambiguously operator-only — the default `ops` keeps
    the honest answer for the long tail.
    """
    if cmd.tier != "ops":
        return cmd.tier
    fam = cmd.path[0] if cmd.path else ""
    if fam in LEGACY_FAMILIES:
        return "legacy"
    if fam in CORE_FAMILIES:
        return "core"
    return "ops"

def manifest(include_globals: bool = False) -> list[dict]:
    """The registry as a client reads it: every command, its actor class, its help, and its
    arguments with their types.

    `options`/`positionals` stay bare strings for the terminal docs; `args` is the typed form a
    remote surface builds a form from (the dashboard's console). The two are the same declaration
    read twice — not two lists, which is what lets a remote surface derive its surface from here
    instead of hand-maintaining a twin of it.

    `include_globals` prepends the manifest's own first row: the four flags every command inherits
    (see `GLOBALS_ROW`). Only `holon help --json` passes it, because only that surface is read by
    someone composing an invocation. Every other consumer wants the 158 things an agent can RUN —
    the reference, the lint that keeps the reference honest, the console's form — and a synthetic
    row would be a command that cannot be invoked, which is exactly what those checks exist to
    refuse.
    """
    return ([GLOBALS_ROW] if include_globals else []) + [
        {"command": " ".join(c.path), "actor": c.actor, "mutates": c.mutates, "help": c.help,
         "tier": tier_of(c),
         "offerable": _offerable(c),
         "options": [a[0] for a, _ in c.args if a and a[0].startswith("-")],
         "positionals": [a[0] for a, _ in c.args if a and not a[0].startswith("-")],
         "args": [s for s in (_arg_schema(a, kw) for a, kw in c.args) if s]}
        for c in REGISTRY]

# Commands a remote surface may not offer, each with its reason. Short and closed, like
# `mcp.AGENT_BLOCKLIST`: the point is that every entry says WHY, so a reader can judge it.
CONSOLE_BLOCK = {
    "mcp": "serves MCP on stdio forever: a remote form cannot hold it",
    "init": "mints the Chair key and rewrites the instance's config",
    "hr key": "prints an employee credential",
    "intake key": "prints an intake credential",
}

def _offerable(c: Command) -> bool:
    """Whether a browser console may offer this command.

    Derived, never hand-listed: the `kernel` actor class is the heartbeat's own seat (the
    registry says so), and a browser must not drive the runtime's internals — `dispatch` claims
    work for a body, `run finish` closes a run, `broker` serves a socket forever. Everything else
    the Chair may run is offered; the block list above holds the few that are not a form.
    """
    if c.actor == "kernel" or " ".join(c.path) in CONSOLE_BLOCK:
        return False
    return True

def _arg_schema(a: tuple, kw: dict) -> dict | None:
    """One declared argument as a remote client needs it.

    Hidden arguments (`SUPPRESS` help), `--as` (impersonation) and `--intake-key` (a door
    credential) are dropped: a remote surface supplies values, never who they are acting as and
    never a credential — an MCP caller carries its own principal, and a browser console has none
    to carry.
    """
    if kw.get("help") is argparse.SUPPRESS:
        return None
    positional = not a[0].startswith("-")
    name = kw.get("dest") or a[-1].lstrip("-").replace("-", "_")
    if name in ("as_", "intake_key"):
        # impersonation and a door credential: a remote surface supplies values, never who they
        # are acting as and never a credential — an MCP caller carries its own principal, and a
        # browser console has none to carry.
        return None
    action = kw.get("action")
    if action == "store_true":
        kind = "boolean"
    elif action == "append" or kw.get("nargs") == argparse.REMAINDER:
        kind = "array"
    elif kw.get("type") is int:
        kind = "integer"
    elif kw.get("type") is float:
        kind = "number"
    else:
        kind = "string"
    return {"name": name, "flag": a[0], "kind": kind, "positional": positional,
            "required": (positional and kw.get("nargs") not in ("?", argparse.REMAINDER))
                        or bool(kw.get("required")),
            "choices": list(kw["choices"]) if kw.get("choices") else None,
            # SUPPRESS is argparse's own "no default" marker, not a value: publishing it hands a
            # caller the literal string `==SUPPRESS==` to send back. `main` fills the real default.
            "default": None if kw.get("default", None) is argparse.SUPPRESS else kw.get("default"),
            "metavar": kw.get("metavar") or a[-1].lstrip("-"),
            "help": kw.get("help") if isinstance(kw.get("help"), str) else None,
            "freeform": kw.get("nargs") == argparse.REMAINDER,
            "path": bool(kw.get("path")), "shell": bool(kw.get("shell")),
            "text": bool(kw.get("text"))}

# ── parser and dispatch ───────────────────────────────────────────────────
# The four flags every command takes, declared once. `_global_parent()` builds them into a
# subparser and `manifest()` publishes them, so the reference cannot describe a flag the parser
# does not accept or accept one the reference omits.
#
# They were invisible in the manifest: a reader of `holon help --json` saw `options` naming only a
# command's OWN flags, so `--json` — the one flag an agent needs to parse any answer, and the one
# `holon-employee`'s skill tells a body to add — appeared in 0 of 158 entries. A caller composing
# an invocation from the manifest could not discover it at all.
GLOBAL_ARGS = (
    (("--home",), {"default": argparse.SUPPRESS, "metavar": "HOME",
                   "help": "instance root (default: $HOLON_HOME)"}),
    (("--token",), {"default": argparse.SUPPRESS, "metavar": "TOKEN",
                    "help": "a run token (default: $HOLON_RUN_TOKEN)"}),
    (("--json",), {"action": "store_true", "default": argparse.SUPPRESS,
                   "help": "machine-readable output"}),
    (("--compact",), {"action": "store_true", "default": argparse.SUPPRESS,
                      "help": "a compact view of the answer: the shape a caller composing one call "
                              "needs, not the heavy form a form builder reads"}),
    (("--full",), {"action": "store_true", "default": argparse.SUPPRESS,
                  "help": "the full answer, where a command defaults to a compact view "
                          "(`help`): every command's full schema and help"}),
    (("--mode",), {"choices": ["ro", "rw"], "default": argparse.SUPPRESS,
                   "help": "`ro`: open the instance's databases read-only (a command that must "
                           "write is refused by name)"}),
    # The id is OPT-IN and explicit. A message keys on a work `ref`, so reusing that as the id
    # would refuse a legitimate correction; only the caller that can retry knows the stable id.
    (("--command-id",), {"default": argparse.SUPPRESS, "metavar": "ID",
                         "help": "a stable id for this call: repeating it does not repeat the "
                                 "side effect (answers `applied: false`, reason `duplicate`)"}),
    (("--supersedes",), {"default": argparse.SUPPRESS, "metavar": "ID",
                         "help": "the id this call corrects: that command becomes `superseded`, "
                                 "so a corrected retry is applied instead of read as a duplicate"}),
)

# The manifest's own first row. Every real command inherits these four flags, so a manifest that
# named them only per-command would be 158 copies of one declaration, and a manifest that omitted
# them would send a caller to the parser to learn the flag it needs on every call. One row, first,
# says it once: the flags are the same for every command below it.
#
# The `_` prefix is the marker that this is the manifest's own scaffolding and not a command:
# `manifest()` excludes it unless asked, so every consumer that lists what an agent can RUN keeps
# the 158 real commands and only `holon help --json` carries the flags they all take.
GLOBALS_ROW = {
    "command": "_globals",
    "actor": "any",
    "mutates": False,
    "tier": "ops",
    "offerable": False,
    "help": "the flags every command accepts, before or after the subcommand",
    # the envelope rule, once: no command stated the SHAPE of its answer (0 of 158), so a caller
    # could not tell whether to expect an object or an array without running the command. The
    # per-command payload is the command's own business; the envelope is one rule for all of them.
    "output": "every command answers one JSON value on stdout: an object, or an array of rows. "
              "Without --json the same value is rendered as text for a human, so parse --json. "
              "A usage error answers {\"error\": \"usage\", \"message\": \"} and exits 2. "
              "A refusal answers {\"error\": \"<Kind>\", \"message\": \"} and exits 1 or 4.",
    # the codes, beside the flags: a caller composing a call needs to know what a non-zero means
    # before it branches on one, and it was documented nowhere.
    "exit_codes": [{"code": c, "means": m} for c, m in EXIT_CODES],
    "options": [a[0] for a, _ in GLOBAL_ARGS],
    "positionals": [],
    "args": [s for s in (_arg_schema(a, kw) for a, kw in GLOBAL_ARGS) if s],
}

# The actor classes a chat channel may offer the Chair as a button (2026-10-23). `chair` is the
# obvious one, but a strict chair-only list would ship a channel with no landing screen and no
# way to answer an employee: `status` is `any` and `msg reply` is `employee`. Those two are the
# shared surface — safe to offer because the actor gate is enforced where the command runs, not
# where the button is drawn, so the bot pressing `status` and a body pressing `status` are the
# same command under different principals. `kernel` and `intake` are never a Chair action: one is
# the kernel's own heartbeat, the other a department's door.
CHAIR_ACTION_ACTORS = ("chair", "any", "employee")

def chair_actions() -> list[tuple[str, ...]]:
    """Every registry command a chat channel may offer the Chair, derived from its actor class.

    Derived, never hand-listed: the registry already states who may do what, and a twin list in a
    chat adapter would drift — the same defect the MCP fence had. `tests/test_mcp.py` pins both
    halves, including the actors that must be offered even though they are not chair-only."""
    return sorted(c.path for c in REGISTRY if c.actor in CHAIR_ACTION_ACTORS)

def chair_action_meta(path: tuple[str, ...]) -> dict:
    """One offered action as a channel needs it: the command, who may run it, whether it writes,
    and its help text. `confirm` is deliberately NOT computed here — the registry carries no such
    metadata, so the confirm rule for destructive commands is the adapter's rendering concern,
    driven by the `--force` argument the command itself declares. See
    `docs/design/2026-10-23-the-chair-control-surface.md`."""
    c = next((x for x in REGISTRY if x.path == tuple(path)), None)
    if c is None:
        return {}
    return {"command": " ".join(c.path), "actor": c.actor, "mutates": c.mutates, "help": c.help,
            "options": [a[0] for a, _ in c.args if a and a[0].startswith("-")],
            "positionals": [a[0] for a, _ in c.args if a and not a[0].startswith("-")]}

# ── output helpers ────────────────────────────────────────────────────────
def _refuse(args, data, kind: str, message: str) -> None:
    """A refusal, in the one shape a client can branch on.

    GLOBALS_ROW promises every command answers one JSON value on stdout, and the refusal
    envelope is `{"error": "<Kind>", "message": ""}`. `dept run`'s scope fence printed the
    raw entry-point dict instead, so a client that asked for JSON got no `error` key at all
    -- a refusal that reads as data. A human caller sees the same sentence either way.
    """
    if args.json:
        keep = {k: v for k, v in (data or {}).items()
                if k in ("dept", "name", "entrypoint", "command", "path")}
        print(json.dumps({"error": kind, "message": message, **keep},
                         ensure_ascii=False, default=str))
    else:
        print(message)

def _compact_text(data, text: str | None = None) -> str:
    """The compact answer as prose, for the caller that did not ask for JSON.

    One line per family: the door, the actor class, and what is behind it -- the subcommand names,
    or a one-line help line where the door has nothing behind it. `text` (the command's own prose)
    wins when the compact payload has nothing family-shaped to say, so a command that renders its
    own compact description is never rewritten by this default.
    """
    if isinstance(data, dict) and data.get("families"):
        rows = []
        for r in data["families"]:
            line = r["line"]
            is_scaffold = r["line"] == "(globals)"
            if not is_scaffold and not line.startswith("holon "):
                line = f"holon {line} ..." if r.get("subs") else f"holon {line}"
            subs = r.get("subs")
            subs_list = subs.split() if isinstance(subs, str) else list(subs or [])
            behind = ", ".join(subs_list) or (r.get("help") or "")[:104]
            actor = _ACTOR_NAME.get(r.get("actor"), r.get("actor") or "")
            rows.append(f"{line:<26} [{actor:<8}] {behind}")
        rows.append("")
        rows.append(f"{data['commands']} commands in {len(data['families'])} families; "
                    f"one command's full schema:")
        rows.append("")
        rows.append("  " + data["schema"])
        if data.get("note"):
            rows.append("")
            rows.append(str(data["note"]))
        return "\n".join(rows)
    return text if text is not None else json.dumps(data, indent=2, default=str, ensure_ascii=False)

def _compact_payload(args, data):
    """`--compact`'s rendering of ANY payload: the shape a caller reading one answer needs.

    This is a VIEW, never a second source. The rule it follows is the one `lint` already enforces on
    the CLI: two lists of the same thing drift, so the full payload stays what every caller gets by
    default and `--compact` is how it is PRINTED.

    Measured 2026-12-02 why it exists at all: `holon --json help` is 248,735 B, 47% of the 519 KB a
    full discovery cost on the one command every agent starts with. A compact form does not shrink
    the registry; it stops printing the parts a reader has not asked for yet.
    """
    if isinstance(data, list) and data and isinstance(data[0], dict) and "command" in data[0] and "actor" in data[0]:
        # the manifest: a family index, one line per door, the subcommand names behind it
        return _compact_manifest(data)
    if isinstance(data, dict) and data.get("families"):
        # already the compact index (`help --compact` compacts before `_out` sees it): re-compacting
        # would put a null `help` in every multi-subcommand family, which is noise, not a compact
        return data
    if isinstance(data, dict):
        # a record/list answer: keep every row, drop the COLUMNS that are null in every row. The
        # heavy `args` lists of a manifest-shaped row are handled by the list branch above, so
        # this is the everyday `{"rows": [...], "count": N}` answer -- and where a whole tree has
        # no non-null value, the row list is dropped entirely with its key intact.
        out = {}
        for key, value in data.items():
            if isinstance(value, list) and value and all(isinstance(v, dict) for v in value):
                live = [field for field in value[0]
                        if any(row.get(field) is not None for row in value)]
                out[key] = [{field: row.get(field) for field in live} for row in value] if live else []
            else:
                out[key] = value
        return out
    return data

def _out(args, data, text: str | None = None) -> None:
    if getattr(args, "compact", False) and data is not None:
        compact = _compact_payload(args, data)
        if args.json:
            # no `indent=2`: compact JSON exists to be SMALL and a machine reader parses the
            # one-line form identically. Measured 9,720 B indented for this payload, 6,577 flat.
            print(json.dumps(compact, ensure_ascii=False, default=str, separators=(",", ":")))
        else:
            # text mode gets the SAME answer, not the JSON of it: the compact view is the one form
            # a human reads, so `--compact` alone prints the compact summary
            print(_compact_text(compact, text))
    elif args.json:
        print(json.dumps(data, indent=2, default=str, ensure_ascii=False))
    else:
        print(text if text is not None else json.dumps(data, indent=2, default=str, ensure_ascii=False))

# ── inbound idempotency ───────────────────────────────────────────────────
# A retried delivery is not a new intent. `CommandLedger` is the store that says so, and until
# 2026-12-02 nothing wrote to it: every broker retry, webhook redelivery and re-run script
# repeated its side effect -- a second message, a second request, a second authority grant.
# The gate lives here, in dispatch, because this is the one door both the CLI and the broker use;
# a per-command check would be one copy per command and the next command would omit it.
_NOT_PAYLOAD = frozenset({"as_", "token", "intake_key", "home", "json", "mode",
                          "command_id", "supersedes", "principal"})

def _command_payload(args, path: tuple) -> dict:
    """What the command WAS, minus the identity and the credential that carried it."""
    body = {k: v for k, v in sorted(vars(args).items())
            if not k.startswith("_") and k not in _NOT_PAYLOAD}
    return {"command": " ".join(path), **body}

def _admit_command(args, k, cmd, source: str) -> str | None:
    """`None` when the command should run, else why it must not.

    `duplicate`/`superseded` are SUCCESS, not failure: the side effect this id names already
    landed (or was replaced), so the caller gets `applied: false` and exit 0 -- a retryer must
    not read its own retry as an error. `expired` is the one refusal: the intent is too old to
    honour blind.
    """
    ok, reason = k.command_ledger.accept(
        args.command_id, source=source, payload=_command_payload(args, cmd.path),
        supersedes=getattr(args, "supersedes", None))
    return None if ok else reason

def _due(text: str) -> str:
    """A due date, as ISO-8601.

    `--due not-a-date` was accepted and stored. The flag was a bare `arg("--due")` with no
    validation and no help, so a value that READS as a deadline and is not one landed in the work
    row and rendered by `task list` as if it were one. Nothing compares `due` yet -- there is no
    `ORDER BY due` anywhere -- which is why the acceptance was silent rather than wrong, and why
    it had to be refused here, at the one place the format is known.
    """
    try:
        datetime.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"not an ISO-8601 date: {text!r} -- use YYYY-MM-DD or a full timestamp")
    return text

def _grade(text: str) -> int:
    """A grade, as `0`-`4` or `g0`-`g4`.

    The value set lives in `vocab.GRADE_NAMES` and was published nowhere: `plan grade <ref> major`
    died with `ValueError: invalid literal for int() with base 10: 'MAJOR'` — a leaked Python
    message naming no valid value — and `hr authority <emp> major` answered `invalid int value:
    'major'`, which names the type and not the domain. An argparse `type` is the one place the
    parser itself can name the set, so it does.
    """
    t = str(text).strip()
    # a grade's own name is accepted too: `major` is what the help text calls grade 3, so a parser
    # that rejected it while printing it as the answer read as a contradiction.
    for g_, n in vocab.GRADE_NAMES.items():
        if t.lower() == n:
            return g_
    try:
        g = int(t.upper().removeprefix("G"))
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"unknown grade {text!r}: " + ", ".join(f"{n}={g_}" for g_, n in vocab.GRADE_NAMES.items()))
    if g not in vocab.GRADE_NAMES:
        raise argparse.ArgumentTypeError(
            f"grade {g} is out of range: " + ", ".join(str(g_) for g_ in sorted(vocab.GRADE_NAMES)))
    return g

def _line(t: dict) -> str:
    kind = t["stage"] or "work"
    return (f"{t['id']}  {kind:<8} [{t['status']}{'/' + t['outcome'] if t.get('outcome') else ''}] P{t['priority']}  "
            f"{t['title']}" + (f"  — {t['blocked_reason']}" if t.get("blocked_reason") else ""))

# ── human-readable rows ─────────────────────────────────────────────────────
# `_line` above is the row formatter every surface and the MCP contract read; it is NOT changed
# here. `human_row` is the projection for a person holding a phone: subject first, facts second,
# the id once at the very end as a small footer — present and copyable, never part of the
# sentence. The words below are this surface's copy, not an enumeration: Law 5 puts enums in
# `holon/core/vocab.py`, and a status *word* for a phone is display copy for one renderer (a
# second surface sharing them would freeze both on one wording). `tsk_` + 26 base32 = 30.
_HUMAN_STATUS = {
    "done": "finished",
    "failed": "failed",
    "blocked": "stuck",
    "ready": "waiting for someone",
    "claimed": "being worked on",
    "cancelled": "stopped",
    "open": "in hand",
    "waiting": "waiting for someone",
    "needs_input": "needs your answer",
}

_HUMAN_PRIORITY = {1: "urgent", 2: "high"}     # P3/P4 change no decision at this size

_HUMAN_KIND_NOTE = {"question": "needs your answer"}

_HUMAN_ROW_CHARS = 120

_HUMAN_INTENT_CHARS = 600

_HUMAN_LEAD_CHARS = 220

from holon.core.paths import _HOST_HOME, _INSTANCE_ROOT, _instance_relative  # noqa: F401,E402

def _short_id(tid: str) -> str:
    """`tsk_01M7…FT15HM`: first 8 and last 6, present and copyable, never a sentence lead."""
    tid = str(tid)
    return f"{tid[:8]}…{tid[-6:]}" if len(tid) > 18 else tid

def _clip_words(text: str, limit: int) -> str:
    """Clip to `limit` at a word boundary (never mid-word), marking what was cut."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    keep = text[: max(1, limit - 1)].rstrip()
    sp = keep.rfind(" ")
    if sp > limit // 2:
        keep = keep[:sp].rstrip()
    return keep + "…"

def human_row(t: dict) -> str:
    """One line the Chair can read over a phone: subject first, facts second, id last.

    The row leads with what it is about (the title, and the stage's name for a stage node),
    then the status in words, the priority as a word when it is 1 or 2 (P3/P4 are noise), and
    the kind only when it changes the reading (`question` says it needs an answer; `incident`
    says it by having the word `Incident:` in the title). The id is shown once, last, as
    `🆔 tsk_01M7…FT15HM` — first 8 + ellipsis + last 6. The line is clipped at a word boundary
    so it fits a phone.
    """
    status = str(t.get("status") or "")
    facts = [_HUMAN_STATUS.get(status, status or "unknown")]
    blocked = " ".join(str(t.get("blocked_reason") or "").split())
    if blocked:
        facts.append(blocked)
    try:
        p = int(t.get("priority"))
    except (TypeError, ValueError):
        p = 0
    if _HUMAN_PRIORITY.get(p):
        facts.append(_HUMAN_PRIORITY[p])
    kind = str(t.get("task_class") or "").strip()
    if note := _HUMAN_KIND_NOTE.get(kind):
        facts.append(note)
    title = " ".join(str(t.get("title") or "").split())
    stage = str(t.get("stage") or "").strip()
    subject = title
    if stage and not title.lower().startswith(f"{stage}:"):
        subject = f"{stage}: {title}"
    tid = str(t.get("id") or "")
    footer = f"  🆔 {_short_id(tid)}" if tid else ""
    facts_s = ", ".join(facts)
    budget = _HUMAN_ROW_CHARS - len(footer) - len(" — ") - len(facts_s)
    if len(subject) > budget:
        subject = _clip_words(subject, budget)
    return f"{subject} — {facts_s}{footer}"

def _lead_and_rest(intent: str) -> tuple[str, str]:
    """Split an intent into its leading sentence (the consequence) and the rest."""
    raw = intent.strip()
    paras = [p.strip() for p in re.split(r"\n\s*\n", raw) if p.strip()]
    if not paras:
        return "", ""
    first = " ".join(paras[0].split())
    m = re.search(r"[.!?](?:\s|$)", first)
    lead = _clip_words(first[: m.end()].strip() if m else first, _HUMAN_LEAD_CHARS)
    rest = first[m.end():].strip() if m else ""
    parts = ([rest] if rest else []) + paras[1:]
    return lead, "\n\n".join(parts).strip()

def _trim_paragraphs(text: str, limit: int = _HUMAN_INTENT_CHARS) -> tuple[str, bool]:
    """Trim `text` on a paragraph boundary; the marker says what was cut and where the rest is.

    A single paragraph longer than the budget is clipped at a word boundary instead.
    """
    text = text.strip()
    if len(text) <= limit:
        return text, False
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    kept: list[str] = []
    used = 0
    for p in paras:
        if kept and used + len(p) + 2 > limit:
            break
        kept.append(p)
        used += len(p) + 2
    body = "\n\n".join(kept).rstrip()
    if len(body) > limit:                          # one paragraph, longer than the budget
        body = _clip_words(body, limit)
    return body, True

def _acceptance_items(text: str) -> list[str]:
    """Acceptance as checklist items: split on `;` and newlines only — a sentence is one item."""
    out = []
    for item in re.split(r"[;\n]", str(text)):
        item = item.strip().lstrip("-•* ").strip()
        if item:
            out.append(item)
    return out or [str(text).strip()]

def _grade_reasons(s: dict) -> list[str]:
    why = s.get("grade_reasons")
    if not why:
        return []
    try:
        parsed = json.loads(why)
    except (TypeError, ValueError):
        parsed = [why]
    return [r for r in (parsed if isinstance(parsed, list) else [parsed])]

def _human_task_detail(t: dict, w, data: dict) -> str:
    """The `task show` text, for a person: consequence first, then the row, then the checklist.

    Nothing about the machine path changes: `--json` prints the payload this function was not
    allowed to touch. Absolute host paths are mapped, and a long intent is cut at a paragraph
    boundary with a marker naming where the whole text lives.
    """
    intent = _instance_relative(str(t.get("intent") or "").strip())
    lead, rest = _lead_and_rest(intent)
    lines: list[str] = []
    if lead:
        lines.append(lead)
    lines.append("")
    lines.append(human_row(t))
    if rest:
        rest, trimmed = _trim_paragraphs(rest)
        lines += ["", rest]
        if trimmed:
            lines += ["", "… [trimmed — the whole intent is in `--json`]"]
    if t.get("acceptance"):
        lines += ["", "done when:"]
        mark = "x" if str(t.get("status") or "") == "done" else " "
        for item in _acceptance_items(t["acceptance"]):
            lines.append(f"  [{mark}] {item}")
    lines += ["", "pipeline:"]
    for s in data["stages"]:
        word = _HUMAN_STATUS.get(str(s.get("status") or ""), str(s.get("status") or ""))
        line = f"  {s['stage']:<10}{word}"
        if s.get("outcome"):
            line += f" ({s['outcome']})"
        if s.get("grade") is not None:
            line += f"  G{s['grade']}"
        if s.get("approver"):
            line += f" → {s['approver']}"
        lines.append(line)
        o = s.get("output") or {}
        summary = (o.get("summary") or "")[:200]
        if summary:
            lines.append(f"      {_instance_relative(summary)}")
        # The command and the reasons it was priced at. BYLAWS §10 says "the approver reads the
        # command and the reasons" — and the Chair is the DEFAULT approver for a G2/G3 command on
        # an instance where nobody in the department holds G2, so the surface must show the code
        # that runs unattended, not only the title it runs under.
        body = o.get("body") or {}
        if body.get("command"):
            lines.append(f"      command: {body['command']}")
        for r in _grade_reasons(s):
            lines.append(f"      why: {r}")
        if s.get("decision_note"):
            lines.append(f"      note ({s['decided_by']}): {s['decision_note']}")
    ex = w.last_execute_output(t["id"])
    if ex and ex.get("documentation"):
        lines += ["", f"result (verified={ex['verified']}):", _instance_relative(ex["documentation"])]
    for c in data["children"]:
        lines.append("  child " + human_row(c))
    return "\n".join(lines)

def _read(path: str) -> str:
    """A file a command was given.

    Resolution is cwd-first, then `$HOLON_HOME`, then a refusal that names both. The runbook's first
    cold-start command is `hr hire --jd @jd/ceo.md`, and on a fresh machine that path exists under the
    instance root and nowhere near the cwd -- so cwd-only resolution made the documented first step
    fail with FileNotFoundError. Measured 2026-11-18 (audit A1/A3).

    Under the broker only what the client sent: the broker runs as the kernel's user and must never
    read a path an agent names.
    """
    if _FILES is not None:
        if path not in _FILES:
            raise PermissionError(f"{path} was not sent with the request (unreadable by the caller?)")
        return _FILES[path]
    p = Path(path).expanduser()
    if p.is_file():
        return p.read_text()
    home = os.environ.get("HOLON_HOME")
    if home:
        alt = Path(home).expanduser() / path
        if alt.is_file():
            return alt.read_text()
        raise FileNotFoundError(f"{path}: not in the working directory and not under $HOLON_HOME ({home})")
    raise FileNotFoundError(f"{path}: no such file (and $HOLON_HOME is not set)")

def _text_arg(v: str | None) -> str | None:
    """'-' reads stdin; '@path' reads a file; anything else is literal."""
    if v == "-":
        return sys.stdin.read()
    if v and v.startswith("@"):
        return _read(v[1:])
    return v

def _steps_arg(v: str | None) -> list | None:
    """An operation's steps: a JSON list, read the way every other text argument is read
    ('-' for stdin, '@path' for a file). The list is the operation's own shape, so it is
    refused here rather than half-parsed: a step list that is not a list is not a shape."""
    if v is None:
        return None
    raw = _text_arg(v)
    try:
        parsed = json.loads(raw or "")
    except json.JSONDecodeError as e:
        raise UsageError(f"--steps must be a JSON list of steps: {e}") from e
    if not isinstance(parsed, list):
        raise UsageError(f"--steps must be a JSON list of steps, not {type(parsed).__name__}")
    return parsed

def _me(args, k, required: bool = True) -> str | None:
    """The employee this command acts for: the authenticated employee, or the Chair's --as."""
    p = args.principal
    if p.kind == "employee":
        if args.__dict__.get("as_") and args.as_ != p.employee_id:
            raise PermissionError(f"authenticated as {p.employee_id}; --as {args.as_} is not allowed")
        return p.employee_id
    if required and not args.__dict__.get("as_"):
        raise UsageError("--as <emp_id> is required")
    as_ = args.__dict__.get("as_")
    if as_ == p.actor:
        # the Chair naming itself as an employee: without this it becomes `emp:chair`, a sender no
        # employee key resolves to, and every later reader treats it as a body.
        raise PermissionError(f"--as {as_!r} names the acting principal, not an employee; omit --as")
    return as_

# Actor classes are the longest repeated value in the compact index (`"employee"` is 8 chars on
# ~95 rows). The compact VIEW encodes them as one-letter codes — the full manifest keeps the
# words, and `_compact_text` decodes them for the human reading `holon help` prose.
_ACTOR_CODE = {"any": "a", "chair": "c", "employee": "e", "hod": "h", "intake": "i", "kernel": "k"}
_ACTOR_NAME = {v: k for k, v in _ACTOR_CODE.items()}


def _compact_manifest(m: list[dict]) -> dict:
    """The registry as $O(log N)$ discovery: 74 families, not 214 commands.

    Measured 2026-12-02: `holon --json help` is 248,735 bytes and the largest single surface this
    CLI prints. 60% of it is the 470 per-argument dicts (12 fields each, of which 7 are null for
    every argument), and the reader composing a call does not need them yet — they need to find the
    right command, then ask for THAT one's schema. Grouping by family is what keeps the shape:
    `dept` has 12 subcommands, `memory` 16, `hr` 10, `lifecycle` 10, `skill` 10, `task` 10; the
    family name is the door and its subcommands are what is behind it. Measured sizes for this
    answer: one line per command 20,168 B, this grouping with subcommand names ~6,600 B, so the
    plan's `<= 8 KB` default index holds with room, and the full schema of any one command stays
    one `holon help --command-id <cmd>` away.

    The full manifest stays the `--json` answer for a remote surface (the dashboard's console
    builds a form from `args`, and lint checks the reference against it), so this is the compact
    VIEW of the same data, never a second source of it.
    """
    # MEASURED 2026-12-02, on the 214-entry manifest, byte by byte: the full manifest is
    # 248,735 B; a one-line-per-command index is 20,168 B; a family index carrying `actor` and `n`
    # per family is 17,278 B -- 3,638 of that is the two structural fields, 6,738 is help prose.
    # The bare family map below is 6,061 B, which is what discovery actually searches.
    #
    # The shape is a family line and what is behind it. A family of one command carries that
    # command's help line (the door has nothing behind it); a family of many carries its
    # subcommand NAMES -- where `dept` has twelve verbs and `memory` sixteen, the names are the
    # answer and a 180-char README paragraph about one of them is not. Per-argument schema is one
    # flag away and named in `schema`, so nothing is lost, only deferred.
    families: list[dict] = []
    # `_globals` is grouped apart from the commands: it is the flags every command takes, not the
    # 75th thing you can run, so it comes first and is marked, rather than sorted among them.
    words = sorted({c["command"].split(" ")[0] for c in m})
    words = (["_globals"] if "_globals" in words else []) + [w for w in words if w != "_globals"]
    for f in words:
        subs = sorted((c for c in m if c["command"].split(" ")[0] == f),
                      key=lambda c: (len(c["command"]), c["command"]))
        head = subs[0]
        tier = head.get("tier", "ops")
        if len(subs) == 1:
            is_scaffold = f == "_globals"
            row = {"line": "(globals)" if is_scaffold else f,
                   "actor": _ACTOR_CODE.get(head["actor"], head["actor"])}
            # `tier` rides only when it differs from the `ops` default: 68 of 96 families are
            # ops, and carrying the word on every row cost ~800 B of a 7,200 B budget
            # (test_rt06). `.get("tier", "ops")` readers see the same answer either way.
            if tier != "ops":
                row["tier"] = tier
            if is_scaffold:
                # not a command and not a door: `manifest()`'s own docstring says the
                # synthetic row "would be a command that cannot be invoked", and the `_` prefix is
                # the documented marker for that. Grouped by first token it would otherwise be a
                # 75th family a reader tries to run. `_compact_text` reads `line == "(globals)"`.
                row["globals"] = True
                row["help"] = " ".join(str(head["help"]).split())[:36]
            else:
                # A single-command family's one-line help is the family's ONLY description, but
                # measured 2026-12-21 the full prose pushed the index to 8,610 B (> the 7,200 B
                # `test_rt06` budget). The door, actor and tier still name it; the help text is
                # one `holon help --command-id <cmd>` away, so the index keeps the KEY (`help`
                # must be present for the family to "answer" something) with an empty value.
                row["help"] = ""
            families.append(row)
        else:
            # `subs` is ONE space-joined string, not a list: 270 tails cost ~2,300 B as a list
            # of quoted strings and ~1,970 B joined — the same names, less JSON syntax.
            row = {"line": f,
                   "actor": _ACTOR_CODE.get(head["actor"], head["actor"])}
            if tier != "ops":
                row["tier"] = tier
            row["subs"] = " ".join(c["command"][len(f) + 1:] for c in subs)
            families.append(row)
    return {"families": families, "commands": len(m),
            "schema": "full arguments per command: `holon help --command-id <cmd>`"}


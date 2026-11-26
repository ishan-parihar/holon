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


# ── registry ──────────────────────────────────────────────────────────────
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


REGISTRY: list[Command] = []


# Argument metadata the registry carries but argparse does not know. Stripped before
# `add_argument`, published by `manifest()` so a remote surface never has to guess which values are
# a filesystem path the kernel will open (`path`) or a command line it will execute (`shell`).
# A browser supplies values; it does not supply paths or commands, so a form built from the
# registry can refuse the shapes the Chair has no reason to type there.
ARG_META = ("path", "shell")


def arg(*a, **k) -> tuple[tuple, dict]:
    """One declared argument.

    `path=True` marks a value that names a file or directory the kernel reads or writes; `shell=True`
    marks a value the kernel executes as a command line. Both are stripped before argparse sees them
    and published by `manifest()`, so a remote surface derives its fence from the declaration instead
    of guessing at it.
    """
    return a, k


AS = arg("--as", dest="as_", metavar="EMP_ID", help="the employee acting (implied by a token or employee key)")


def command(path: str, actor: str, help_: str, *args, mutates: bool = True, readonly: bool = False):
    assert actor in vocab.ACTOR_CLASSES, actor

    def deco(fn):
        REGISTRY.append(Command(tuple(path.split()), fn, actor, help_, list(args), mutates, readonly))
        return fn
    return deco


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


# Argument metadata the registry carries but argparse does not know.
#
# `path` marks a value that names a file or directory the kernel reads or writes; `shell` marks a
# value the kernel executes as a command line; `text` marks a value the kernel may resolve as a
# FILE (`@path`) or as stdin (`-`). A remote surface supplies values, not paths and not commands:
# a browser has no view of the instance's filesystem, and a command line is code. The kernel is
# where that knowledge lives, so the declaration carries it and every surface derives its fence
# from here.
ARG_META = ("path", "shell", "text")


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
    (("--mode",), {"choices": ["ro", "rw"], "default": argparse.SUPPRESS,
                   "help": "`ro`: open the instance's databases read-only (a command that must "
                           "write is refused by name)"}),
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


def _out(args, data, text: str | None = None) -> None:
    if args.json:
        print(json.dumps(data, indent=2, default=str, ensure_ascii=False))
    else:
        print(text if text is not None else json.dumps(data, indent=2, default=str, ensure_ascii=False))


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
# a bare absolute host path identifies the machine and acts on nothing from a phone
_INSTANCE_ROOT = re.compile(r"(?<![\w.])(?:/home|/Users|/root)(?:/[^/\s`)\],]+)*/holon(?P<tail>/[^\s`)\]]*)?")
_HOST_HOME = re.compile(r"(?<![\w.])/(?:home|Users|root)(?:/[^/\s`)\],]+)")


def _instance_relative(text: str) -> str:
    """Map a bare absolute host path in operator-facing prose to a name for it.

    The instance root becomes "the instance's" (keeping the path relative to it, so
    `.../holon/adapters/x.py` still points at something), anything else under a user's home
    becomes "the operator's home". Operator-facing text never carries a host path: it is
    unactionable on a phone and it names the machine. Imported by `holon/execution/service.py`
    for the doctor incident intent (lazily: `cli` loads the registry, the heartbeat does not
    want that on every tick).
    """
    def repl(m: "re.Match[str]") -> str:
        tail = (m.group("tail") or "").lstrip("/")
        return "the instance's" + (f" {tail}" if tail else "")
    if not text:
        return ""
    return _HOST_HOME.sub("the operator's home", _INSTANCE_ROOT.sub(repl, text))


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


# ── organization ──────────────────────────────────────────────────────────
@command("init", "chair", "create the instance, the executive department and the Chair key",
         arg("--rotate-chair-key", action="store_true", help="issue a new Chair key (the old one stops working)"))
def cmd_init(args, k):
    if not k.home.config_file.exists():
        k.home.config_file.write_text(
            "# holon instance config (docs/BYLAWS.md, docs/CONTRACT.md)\n[context]\nbudget_chars = 24000\n\n"
            "[planner]\nenforce_read_only = true\ntrust_harness_read_only = false\n\n"
            "[grading]\nnovelty_min_verified = 3\nsensitive_paths = []\n\n"
            "[autonomy]\n# supervised (safe default) | delegated | autonomous; keys below override the preset\n"
            "mode = \"supervised\"\n# verify_sample_rate = 0.2\n# [autonomy.dept.<slug>]\n# mode = \"delegated\"\n\n"
            "[memory]\npromotion_threshold = 2\n")
    # which checkout migrated this instance (I-04/H-09's silent half): doctor warns when the
    # running code comes from somewhere else — two checkouts, one launcher, was a live hazard.
    # `parents[1]` of this file is the `holon/` package, not the distribution, and doctor compares
    # against the distribution, so the two disagreed by one segment and every cold start warned
    # about a stale checkout that did not exist.
    root = _distribution_root()
    k.auth._put("code_root", str(root))
    path = k.auth.init_chair_key(rotate=args.rotate_chair_key)
    msg = f"holon initialized at {k.home.root}"
    if path:
        msg += f"\nChair key written to {path} (mode 0600). Keep it out of every agent's reach."
    _out(args, {"home": str(k.home.root), "chair_key": str(path) if path else None}, msg)


@command("status", "any", "what needs you, and how the organization is doing", mutates=False)
def cmd_status(args, k):
    counts = k.work.counts()
    mine = k.work.awaiting_approval(vocab.CHAIR)
    delegated = [a for a in k.work.awaiting_approval(None) if a["approver"] != vocab.CHAIR]
    needs = k.work.list(status="needs_input")
    data = {**counts, "awaiting_chair": len(mine), "awaiting_delegated": len(delegated), "needs_input": len(needs),
            "audit_samples": len(k.audit_samples()), "employees": len(k.org.employees()),
            "departments": len(k.org.depts()), "auth": "configured" if k.auth.configured else "OPEN (run holon init)"}
    # The balance reading (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.1, remediation #2):
    # repair load against exploration debt, and the split they imply. It lives on THIS surface
    # because `status` is the one read surface with no exit code -- `doctor` returns 1 on an error,
    # and a reading that shares a gate with the error population is a reading the heartbeat acts
    # on. It is contained for the same reason: a source going away costs its own line, never the
    # command, and never the caller's exit code.
    try:
        from holon.integrity import balance
        data["balance"] = balance.reading(k)
        drives = balance.brief(data["balance"])
    except Exception as e:      # a report that cannot be computed is reported, not raised
        data["balance"] = None
        drives = f"drives: unreadable ({type(e).__name__}: {e})"
    # The variation ledger (docs/design/2026-11-18-the-two-drives-in-tandem.md §4.4, remediation
    # #5): what was tried, and what is still stated with nothing tried against it. It belongs on
    # THIS line because the balance reading's exploration-debt measure reads these two tables --
    # the number and the source it came from, on one surface. Contained separately from the
    # balance reading: a ledger that cannot be read must not cost the drives their line.
    try:
        from holon.execution import variation
        ledger = variation.brief(k)
    except Exception as e:      # a report that cannot be computed is reported, not raised
        ledger = f"variations: unreadable ({type(e).__name__}: {e})"
    _out(args, data, "\n".join([
        "work: " + (", ".join(f"{s}={n}" for s, n in sorted(counts["work"].items())) or "none"),
        "ready stages: " + (", ".join(f"{s}={n}" for s, n in sorted(counts["ready_stages"].items())) or "none"),
        f"awaiting YOUR approval: {len(mine)}   awaiting CEO/HOD approval: {len(delegated)}",
        f"needs your input: {len(needs)}   audit samples to judge: {data['audit_samples']}",
        f"organization: {data['departments']} departments, {data['employees']} employees · auth: {data['auth']}",
        drives, ledger]))


@command("chair-channels", "any",
         "the Chair's channel refs ([chair] channels) — a runtime that fronts a channel runs Chair "
         "commands only for these identities (H8)", mutates=False)
def cmd_chair_channels(args, k):
    _out(args, {"channels": sorted(k.chair_channels())},
         "chair channels: " + (", ".join(sorted(k.chair_channels())) or "(none configured)"))


@command("digest", "chair", "what needs the Chair now, as structured rows: one per item, with the "
         "kind (decision/question/incident/notice), the id and the verb that resolves it. A "
         "channel renders these; it does not have to parse prose",
         arg("--all", action="store_true", help="everything owed, not only what the last digest covered"),
         mutates=False)
def cmd_digest(args, k):
    # The structured twin, readable. Measured live 2026-11-13: `digest_rows()` had NO
    # production caller -- it existed, it was tested, and nothing read it, so the Chair's
    # Telegram carried 36 prose lines with no button on any of them. A command is the
    # smallest thing that gives every renderer the same rows.
    #
    # CHAIR-ONLY, and that is the point: the digest is the Chair's inbox -- what the AOS
    # needs from THEM -- so an employee must not be able to read it. The adapter that draws
    # it runs as the Chair (it holds the Chair key, outside every sandbox), so it is not
    # locked out of the surface it draws.
    since = 0 if args.all else int(k._setting("notify_seq") or 0)
    rows = k.digest_rows(since)
    # "NOTHING NEEDS YOU" IS FALSE WHEN THE QUEUE IS FULL, AND THE CURSOR IS WHY. The digest is a
    # NOTIFICATION cursor -- "what is new since you last looked" -- and the adapters rely on that,
    # because a button per row is how the Chair acts. But the default view therefore goes quiet as
    # soon as the Chair has seen a row once, while the work it announced is still pending. Measured
    # live 2026-11-23: `holon status` said "awaiting YOUR approval: 246" and `holon digest` said
    # "nothing needs you" -- on the surface whose own help says it is "what needs the Chair now".
    #
    # A reader takes the sentence as "no decisions are waiting", which is the opposite of the truth,
    # and it is the exact shape as every wrong-cause defect here: a message whose literal meaning is
    # narrower than what it says. So the empty view names the queue it is not showing, through the
    # SAME derivation `holon status` uses, so the two surfaces cannot disagree about the count.
    if not rows:
        _mine = k.work.awaiting_approval(vocab.CHAIR)
        _tail = ""
        if _mine:
            # GET THE DIRECTION RIGHT. My first version said "`--all` shows what you have not
            # seen", which is BACKWARDS: `--all` sets the cursor to 0 and returns EVERYTHING owed,
            # seen or not (measured 2026-11-23: 525 rows), while the DEFAULT view is the
            # unseen-since-cursor one. Found by the round-100 external review, which then confirmed
            # the count. A sentence that names the wrong flag sends the Chair to the long list they
            # have already read.
            _tail = (f" ({len(_mine)} decision(s) are still waiting -- this view is what is NEW "
                     f"since you last looked; `holon digest --all` shows everything owed, and "
                     f"`holon status` counts the queue)")
        _out(args, rows, "nothing NEW needs you" + _tail)
        return
    _out(args, rows, "\n".join(r["text"] for r in rows))


@command("chair-check", "chair", "is this channel identity the Chair? the seam an inbound channel "
         "adapter resolves a sender through (H8)", arg("identity", metavar="<platform>:<id>"),
         mutates=False)
def cmd_chair_check(args, k):
    # ONE store and one rule. A channel adapter that kept its own list of who the Chair is
    # would be the R5 defect: two identity stores, and the adapter that applies the guard
    # reads neither. Measured live 2026-11-13: the Notion adapter checks its own
    # `chair_users` list while this seam sits unused. The rule lives here, in the kernel,
    # read by everyone.
    #
    # CHAIR-ONLY, so it is not an MCP tool at all: an employee cannot ask "is this identity
    # the Chair?" and learn the answer, and the adapter -- which IS the Chair -- still can.
    p = k.auth.channel_principal(args.identity)
    _out(args, {"identity": args.identity, "actor": p.kind, "chair": p.kind == "chair"},
         f"{args.identity}: {p.kind}")


@command("org", "any", "the org chart", mutates=False)
def cmd_org(args, k):
    out, lines = [], []
    for d in k.org.depts():
        emps = k.org.employees(d["slug"])
        out.append({**d, "employees": emps})
        lines.append(f"{d['slug']}  ({d['name']}, profile {d.get('profile') or '-'})"
                     + (f" — {d['mission']}" if d["mission"] else ""))
        for e in sorted(emps, key=lambda e: not e["is_head"]):
            lines.append(f"  {'HOD ' if e['is_head'] else '    '}{e['id']}  {e['name']}, {e['title']}  "
                         f"[{e['status']}] roles={','.join(e['roles'])} via {e['driver']}")
    _out(args, out, "\n".join(lines) or "no departments")


@command("dept set-head", "chair", "make an employee the head of a department (bylaws maps HOD to "
         "departments.head_id; without this verb a department that lost its head had no way back)",
         arg("dept", help="the department slug"),
         arg("employee", help="the employee to make head"),
         arg("--reason", default="set by the Chair"))
def cmd_dept_set_head(args, k):
    # 2026-11-24 plan C-8. `head_id` is written at hire time when the slot contains `head` and by
    # `fire`'s successor -- and by nothing else, so a department that lost its head had no way
    # back. The Chair's decision could not be represented.
    r = k.org.set_head(args.dept, args.employee, args.reason)
    _out(args, r, "\n".join([
        f"{r['head_name']} is now the head of {r['dept']} (was: {r['previous']})",
        "",
        "A head can hire, reassign and fire inside that department -- the `hod` authority class, "
        "scoped to the department they head."]))


@command("dept clear-head", "chair", "vacate a department's headship without closing the department",
         arg("dept", help="the department slug"),
         arg("--reason", default="vacated by the Chair"))
def cmd_dept_clear_head(args, k):
    before = k.org.dept(args.dept).get("head_id")
    cleared = k.org.clear_head(args.dept, args.reason)
    _out(args, {"cleared": cleared, "previous": bool(before)},
         f"{args.dept} is headless" if cleared
         else f"{args.dept} was already headless")


@command("dept create", "chair", "create a department from a bylaws profile",
         arg("slug"), arg("--name", required=True), arg("--mission", text=True, help="text, '-' for stdin, or @file"),
         arg("--parent", help="parent department slug (default: executive)"),
         arg("--profile", default="light", path=True, help="light | standard | <instance profile> | file.toml"))
def cmd_dept_create(args, k):
    from holon.execution import bylaws
    d = k.org.create_dept(args.slug, args.name, _text_arg(args.mission), args.parent,
                          bylaws.load_profile(args.profile, k.home))
    st = k.org.staffing(d["slug"])
    _out(args, d, f"{d['id']}  {d['slug']} created with profile {d['profile']}; slots to fill: "
                  + ", ".join(f"{s['slot']} ({'+'.join(s['roles'])})" for s in st["slots"]))


@command("dept remove", "chair", "retire a department and everything it owns. A CRITICAL deletion: it "
         "closes the department, its head and its staff, and it refuses when the department still "
         "holds live people, a head, open work or schedules -- pass --force only when the leftovers "
         "are intended. Chair-only: an agent under an autonomous workflow cannot remove a department "
         "on its own judgement, and the refusal names what would be lost",
         arg("dept"), arg("--reason", required=True, help="why it is going; recorded on the event"),
         arg("--force", action="store_true",
             help="the Chair's explicit word that the leftovers are intended"))
def cmd_dept_remove(args, k):
    d = k.org.remove_dept(args.dept, args.reason, force=args.force)
    names = ", ".join(f"{n}={v}" for n, v in d["leftovers"].items() if v) or "nothing"
    # The grant outlives the department unless the operator deletes the block, so name the block
    # and the roots rather than saying "a grant remains" -- the note is the only pointer they get.
    # It goes in the TEXT half, not after `_out`: a caller that asked for `--json` and read stdout
    # had this sentence appended after the object, so `json.loads` failed on a command that
    # succeeded. The roots are already in `d["scope_roots"]`, so the JSON loses nothing.
    note = ""
    if d["scope_roots"]:
        note = (f"\n  ACTION: delete [scope.dept.{d['dept']}] from holon.toml -- it still names "
                f"{len(d['scope_roots'])} root(s), and a scope naming a removed department is a grant "
                f"that outlives what it granted:\n"
                + "\n".join(f"    {r}" for r in d["scope_roots"]))
    _out(args, d, f"{d['dept']} removed; left in place: {names}"
                  + (" (forced)" if d["leftovers"]["live_employees"] or d["leftovers"]["open_tasks"] else "")
                  + note)


@command("dept list", "any", "departments", mutates=False)
def cmd_dept_list(args, k):
    ds = k.org.depts()
    _out(args, ds, "\n".join(f"{d['slug']:<20} {d.get('profile') or '-':<10} head={d['head_name'] or '-'}  {d['name']}"
                             for d in ds))


@command("dept export", "chair", "write a department's archive: its profile, its people (never their "
         "keys), its reach, its checks, its secret PATHS, its operations and its knowledge bases (G12)",
         arg("slug"), arg("--to", required=True, path=True, help="the directory to write the archive into"))
def cmd_dept_export(args, k):
    out = k.export_department(args.slug, args.to)
    _out(args, out, f"archive: {out['path']}\n{out['dept']}: {out['employees']} employees, "
                     f"{out['operations']} operations\n"
                     "note: no secret value and no approval travels with it")


@command("dept import", "chair", "create a department from an archive (G12). The archive's checksums "
         "are verified first: a tampered archive is refused, and nothing is created. Every operation "
         "lands unapproved: an import is not an approval", arg("archive", path=True))
def cmd_dept_import(args, k):
    out = k.import_department(args.archive)
    _out(args, out, f"{out['dept']}: {out['employees']} employees, {out['operations']} operations "
                     f"(all unapproved)\n{out['note']}")


@command("venture import", "chair", "read a venture's four artifacts (_org.yaml, cron-jobs/, smoke.yaml, "
         "scripts/) and make them a department. A dry run unless --apply; every operation lands "
         "unapproved, because an import is not an approval",
         arg("path", path=True), arg("--dept", required=True, help="the department slug to create"),
         arg("--apply", action="store_true", help="create the department and its operations"))
def cmd_venture_import(args, k):
    from holon.execution import ventures
    out = ventures.venture_import(k, Path(args.path).expanduser(), args.dept, dry_run=not args.apply)
    if out["dry_run"]:
        _out(args, out, f"dry run: {out['dept']}\n"
                        f"  charter: {out['charter']}\n"
                        f"  protocols: {out['protocols']} ({out['protocols_with_skills']} with their skills)\n"
                        f"  checks: {out['checks']}   scripts: {out['scripts']}\n"
                        f"  outside reach: {out['outside_reach']} of {out['protocols']}"
                        + (f" — {', '.join(out['outside_reach_titles'][:5])}" if out["outside_reach"] else "")
                        + "\n  nothing written; pass --apply to create it")
        return
    _out(args, out, f"{out['dept']}: {out['operations']} operations, {out['checks']} checks\n"
                    f"{out['note']}")


@command("dept roles", "any", "the department's role slots and who fills them", arg("slug"), mutates=False)
def cmd_dept_roles(args, k):
    st = k.org.staffing(args.slug)
    lines = [f"{st['dept']}: profile {st['profile']} — {'complete' if st['complete'] else 'INCOMPLETE'}"]
    for s in st["slots"]:
        lines.append(f"  {'ok ' if s['ok'] else '-- '} {s['slot']:<12} {'+'.join(s['roles']):<22} "
                     + (", ".join(s["filled_by"]) or f"vacant (needs {s['min']})"))
    lines += [f"  ! {w}" for w in st["warnings"]]
    _out(args, st, "\n".join(lines))


@command("dept profile", "chair", "change a department's bylaws profile", arg("slug"), arg("profile"),
         arg("--reason", required=True))
def cmd_dept_profile(args, k):
    from holon.execution import bylaws
    d = k.org.set_profile(args.slug, bylaws.load_profile(args.profile, k.home), args.reason)
    _out(args, d, f"{d['slug']} now follows profile {d['profile']}")


@command("dept profiles", "any", "available bylaws profiles", mutates=False)
def cmd_dept_profiles(args, k):
    from holon.execution import bylaws
    out = [bylaws.load_profile(n, k.home) for n in sorted(bylaws.profile_paths(k.home))]
    _out(args, out, "\n".join(f"{g['name']:<12} v{g['version']} {g['description']}\n" + "\n".join(
        f"    {s['name']:<12} {'+'.join(s['roles'])}" for s in g["slots"]) for g in out))


@command("dept entrypoints", "any", "what a department RUNS, as declared in [dept.<slug>] -- the other "
         "half of a department beside its reach (`holon scope`). A department whose scripts are "
         "undeclared is invisible here, which is the point: `holon lint` fails on the gap",
         arg("slug", nargs="?", help="one department, or every declared one"),
         mutates=False)
def cmd_dept_entrypoints(args, k):
    eps = k.dept_entrypoints(args.slug)
    if not eps:
        _out(args, eps, f"no declared entry points"
                        + (f" for {args.slug}" if args.slug else " ([dept.<slug>] in holon.toml)")
            + " -- declare them with [[dept.<slug>.entrypoints]]")
        return
    last = None
    rows = []
    for e in eps:
        if last != e["dept"]:
            rows.append(f"{e['dept']}:")
            last = e["dept"]
        rows.append(f"  {'ok ' if e['exists'] else 'MISSING'} {e['name']:<22} {e['command']}"
                    + (f"\n      {e['help']}" if e["help"] else ""))
    _out(args, eps, "\n".join(rows))
    if any(not e["exists"] for e in eps):
        return 1
    return None


@command("dept run", "employee", "run a declared entry point of a department, with the department's "
         "alignment context injected. The script still obeys its own scope: this is an address "
         "for work the department already declares, not a grant to run anything",
         # REMAINDER, not "*": `_arg_schema` computes required = positional and nargs not in
        # ("?", REMAINDER), so "*" published `args` as a REQUIRED STRING and the console's
        # buildArgv threw "dept run needs args" for the no-argument case -- which is most
        # entry points (`dept run community-loo quote`). REMAINDER publishes
        # kind=array/required=false/freeform=true and splits a typed value into argv.
        arg("slug"), arg("name"),
        arg("args", nargs=argparse.REMAINDER,
            help="arguments passed through verbatim (after a `--` if one looks like an option)"),
         arg("--reason", default="", help="why this is being run; recorded on the audit event"))
def cmd_dept_run(args, k):
    ep = k.dept_entrypoint(args.slug, args.name)
    if not ep["exists"]:
        _out(args, ep, f"{args.slug}:{args.name} is declared but its script is missing: {ep['path']}")
        return 1
    # SCOPE, BEFORE ANYTHING RUNS. This help text promised "the script still obeys its own
    # scope" and nothing enforced it: a declaration naming an absolute path outside every
    # root the department holds resolved, reported exists=True, and executed (measured
    # 2026-11-16: a temp file under <tmp>/secret/ ran fine for a department whose roots were
    # empty). A declaration is configuration, and configuration is exactly where a fence
    # belongs -- `dept run` is an address for work the department already declares, not a
    # grant to execute an arbitrary path.
    #
    # The fence is READ from scope() rather than restated here: scope() is the kernel's one
    # answer for "what does this department reach", and a second copy of it would drift.
    roots = [Path(r).expanduser().resolve() for r in (k.scope(args.slug).get("roots") or [])]
    script = Path(ep["path"]).expanduser()
    if not script.is_absolute():
        script = (k.home.root / script)
    script = script.resolve()
    if roots and not any(script.is_relative_to(r) for r in roots):
        _refuse(args, ep, "ScopeError", f"{args.slug}:{args.name} is outside {args.slug}'s scope: {script}\n"
                        f"  reach: {', '.join(str(r) for r in roots) or '(none declared)'}\n"
                        f"  a declaration is configuration, not a grant -- add the root to "
                        f"[scope.dept.{args.slug}] first")
        return FORBIDDEN
    if not roots:
        _out(args, ep, f"{args.slug} has no [scope.dept.{args.slug}] roots, so there is nothing "
                       f"to authorise a run against: {script}")
        return FORBIDDEN
    # The alignment context. A department's mission is what tells an agent (or a script
    # that prints its reasoning) which department it is acting for and why -- without it, a
    # run produces output no reader can place, and the record cannot say what the work was
    # for.
    import sys
    dept = k.org.dept(args.slug)
    # ONLY these four names. The base environment is the kernel's ALLOWLIST, which
    # `k.exec_argv` applies -- not `os.environ`. The first version inherited the whole
    # environment, which is precisely the leak `_check_env` was built to close: measured
    # 2026-11-12, a script-lane command saw HOLON_CHAIR_KEY_FILE and a provider key, read the
    # Chair key, and a fragment landed in the work's own output.
    env = {
        "HOLON_DEPT": args.slug,
        "HOLON_DEPT_NAME": dept.get("name") or "",
        "HOLON_DEPT_MISSION": dept.get("mission") or "",
        "HOLON_ENTRYPOINT": args.name,
    }
    # Execute the RESOLVED path, never the declared string.
    #
    # Measured 2026-11-16: `argv[0]` was the shlex split of the raw `command`, so
    # `scripts/build.py` under a department rooted at <home>/dept-eng ran as
    # `<python> scripts/build.py` with cwd=<home> -- resolving against the INSTANCE root,
    # running a different file than `dept entrypoints` displays, with the fence above
    # measuring a third path. Two addresses for one entry point is the whole defect this
    # declaration exists to remove.
    # Declared defaults first, caller's words after. argparse takes the LAST value for a
    # repeated option, so `dept run career-pipeline engine --domain freelance` overrides the
    # declaration's `--domain job` rather than fighting it -- and a bare
    # `dept run career-pipeline engine` now runs instead of dying on a required argument.
    argv = [*ep["argv"], *ep.get("args", []), *args.args]
    if ep["argv"]:
        argv[0] = ep["path"]
    if argv[0].endswith(".py"):
        argv = [sys.executable, *argv]
    # Through `exec_argv`, not bare `subprocess.run`: isolation.run runs it as the AGENT
    # user when isolation is on. `dept run` is actor `employee` and therefore one of the 76
    # commands in `agent_commands()` -- so an isolated agent reaches it through the broker,
    # and a bare spawn would run the script as the KERNEL user, defeating BYLAWS §11.
    from holon.core.db import log_event, write_txn
    note = (args.reason or "").strip() or f"{args.slug}:{args.name} run by hand"
    code, out = k.exec_argv(argv, cwd=str(k.home.root), env=env, timeout_s=600.0)
    # The event says "ran" only if something ran. It used to be written BEFORE the process
    # with to_status "ran" unconditionally, so a missing interpreter, a kill and a crash all
    # left a row claiming a run that never happened.
    with write_txn(k.wconn):
        log_event(k.wconn, "entrypoint", f"{args.slug}:{args.name}", None,
                  "ran" if code == 0 else "failed", k.actor,
                  f"{note} ({ep['command']})" if code == 0
                  else f"{note} ({ep['command']}); exit {code}")
    # EXIT CODES ARE A CONTRACT: 0/1/2/3/4, and 3 means "nothing to do, not a failure". The
    # fencer above used to return 3, which reads to an agent as an empty queue rather than a
    # refusal, so it now returns FORBIDDEN. A child killed by a signal yields a negative
    # returncode; `sys.exit` truncates it (SIGTERM -> 241), so normalise to a documented code.
    code = code if 0 <= code <= 255 else (128 + -code if code < 0 else code & 0xFF)
    if args.json:
        # --json promises ONE parseable object on stdout. The first version let the child's
        # stdout through and printed no envelope, so a client asking for JSON got prose.
        payload = {
            "dept": args.slug, "entrypoint": args.name, "command": ep["path"],
            "exit": code, "ok": code == 0, "note": note,
        }
        tail = (out or "").strip()
        if tail:
            payload["output"] = tail[-500:]
        print(json.dumps(payload, ensure_ascii=False))
        return code
    _out(args, {"dept": args.slug, "entrypoint": args.name, "exit": code,
                "command": ep["path"], "ok": code == 0},
         f"{args.slug}:{args.name} ran (exit {code})" if code == 0
         else f"{args.slug}:{args.name} failed (exit {code})")
    return code


@command("hr hire", "hod", "hire an employee into a slot (or roles) of a department",
         arg("--name", required=True), arg("--title", required=True), arg("--dept", required=True),
         arg("--jd", required=True, text=True, help="job description: text, '-' for stdin, or @file"),
         arg("--slot", help="fill this slot of the department's profile (gives its roles)"),
         arg("--roles", help="comma list of " + ",".join(vocab.ROLES)),
         arg("--driver", required=True, help="harness driver name (see `holon drivers`)"),
         arg("--reason", required=True), arg("--head", action="store_true", help="make this employee the head"),
         arg("--reports-to"), arg("--task-classes"), arg("--skills"), arg("--max-concurrency", type=int, default=1),
         arg("--status", default="probation", choices=["probation", "active"]),
         arg("--if-not-exists", action="store_true",
             help="if this slot is already filled by a live employee, return that employee instead of "
                  "hiring a second one (makes a replayed genesis idempotent; needs --slot)"))
def cmd_hr_hire(args, k):
    e = k.org.hire(name=args.name, title=args.title, dept=args.dept, job_description=_text_arg(args.jd) or "",
                   roles=args.roles.split(",") if args.roles else None, slot=args.slot, driver=args.driver,
                   reason=args.reason, head=args.head, reports_to=args.reports_to,
                   task_classes=args.task_classes.split(",") if args.task_classes else None,
                   skills=args.skills.split(",") if args.skills else None, max_concurrency=args.max_concurrency,
                   status=args.status, if_not_exists=args.if_not_exists,
                   actor=args.principal.actor)
    _out(args, e, f"hired {e['id']}  {e['name']}, {e['title']} in {e['dept']}" + (" (HOD)" if e["is_head"] else ""))


@command("hr reassign", "hod", "change an employee's roles: the slots it now fills, or explicit roles",
         arg("employee"), arg("--slot", action="append", help="a slot of the department's profile (repeat)"),
         arg("--roles", help="comma list of " + ",".join(vocab.ROLES)), arg("--reason", required=True))
def cmd_hr_reassign(args, k):
    e = k.org.reassign(args.employee, args.reason, roles=args.roles.split(",") if args.roles else None,
                       slots=args.slot, actor=args.principal.actor)
    _out(args, e, f"{e['id']}  {e['name']} now {','.join(e['roles'])}")


@command("hr fire", "hod", "retire an employee; memory passes to the successor", arg("employee"),
         arg("--reason", required=True), arg("--successor", help="employee who inherits the role and memory"))
def cmd_hr_fire(args, k):
    e = k.org.fire(args.employee, args.reason, args.successor, actor=args.principal.actor)
    k.auth.revoke_employee_key(e["id"])
    _out(args, e, f"{e['id']} retired" + (f"; memory passes to {args.successor}" if args.successor else ""))


@command("hr set-driver", "chair", "rebind an employee to another harness driver: they keep their "
         "record, authority and memory (see `holon drivers`)",
         arg("employee"), arg("--driver", required=True), arg("--reason", required=True))
def cmd_hr_set_driver(args, k):
    e = k.org.set_driver(args.employee, args.driver, args.reason)
    _out(args, e, f"{e['id']}  {e['name']} now runs on {e['driver']}")


@command("hr reroute", "chair",
         "re-derive the approver for every ready approval from the current authority table: after "
         "granting a grade, the plans already queued still name the old approver",
         mutates=True)
def cmd_hr_reroute(args, k):
    moved = k.reroute_approvals(actor=vocab.CHAIR)
    _out(args, {"moved": len(moved), "rows": moved},
         f"re-routed {len(moved)} approval(s)"
         + (f": {', '.join(f'{m['grade']}G {m['from']} -> {m['to']}' for m in moved[:8])}"
            if moved else " (nothing was waiting on the old approver)"))


@command("hr authority", "chair", "set an employee's approval ceiling: the grade of plan they may sign off. "
         "The authority table is the approval system's only policy store — a head with no row reads as no authority, "
         "so every approval escalates past them to the CEO and the Chair. "
         "THE TABLE IS PER-CLASS and this command was wildcard-only: `Org.authority_of` reads a `task_class` row "
         "FIRST and falls back to `*`, so a per-class grant is the only way to say 'you may sign THIS KIND of plan' "
         "— and the help text described a policy store the command could not write per key. Measured live "
         "2026-11-26: 19 grants, `*` plus `repair`/`improvement`/`automation` rows, and no `incident`, "
         "so ops' own infrastructure repair kept naming the Chair while its head held `* G2`.",
         arg("employee"), arg("grade", type=_grade,
                               help="0-" + str(max(vocab.GRADE_NAMES)) + " or g0-g" + str(max(vocab.GRADE_NAMES))
                                   + " (" + ", ".join(vocab.GRADE_NAMES[n] for n in sorted(vocab.GRADE_NAMES)) + ")"),
         arg("--reason", required=True),
         arg("--class", dest="task_class", default="*", metavar="CLASS",
             help="the task class this ceiling governs (default '*', every class). A class row beats the "
                  "wildcard for that class and leaves every other class on the wildcard, so 'G3 on incident' "
                  "is a ceiling on incidents only"),
         arg("--force", action="store_true",
             help="write the row directly, as an override, instead of proposing the widening"))
def cmd_hr_authority(args, k):
    ref = args.employee if args.employee.startswith("emp:") else f"emp:{args.employee}"
    # THROUGH THE KERNEL, NOT AROUND IT. This called `org.set_authority` directly, which skipped
    # everything `Kernel.set_authority` exists for: the autonomy policy's `widen_approver`, the
    # refusal of a self-widening, and the proposal that a widening becomes when the answer is not
    # `auto`. The authority table is the only policy store in the system and this was the one
    # writer that logged no `requested_by` and named no approver.
    #
    # `--force` keeps the Chair's override, because a Chair who cannot widen an employee who is
    # blocked on a grade they should hold would be a Chair who has to wait for a proposal about
    # themselves. What changes is that the override is now REQUESTED, and the event says who
    # asked -- so the one consequential table in the system has a trail like every other.
    asked = vocab.CHAIR
    r = k.set_authority(ref, args.task_class, args.grade, args.reason, requested_by=asked,
                        force=args.force)
    if not r.get("applied"):
        _out(args, r, f"{r.get('proposal') or 'authority'}: {r.get('why') or 'not applied'}")
        return
    e = k.org.employee(ref.removeprefix("emp:"))
    how = " (forced)" if args.force else ""
    _out(args, e, f"{e['id']}  {e['name']} may approve up to grade {args.grade} ({args.reason}){how}")
    # A CARD THAT NAMES A GRADE IS NOW WRONG, AND THIS IS THE MOMENT TO SAY SO. The job
    # description is hand-written prose with no generator, so granting the four tiers left the
    # CEO's own card reading "your initial authority is G1" while the table held G3 -- measured
    # live 2026-11-24, and reported by `doctor`'s `card.authority` check an hour later.
    #
    # The doctor catches it on its own cadence and that is enough; what was missing was the fact
    # reaching the operator in the same minute as the grant rather than at the next heartbeat. One
    # line here, no schema, no new mechanism.
    _m = re.search(r"authority is G(\d)", e.get("job_description") or "")
    if _m and int(_m.group(1)) != args.grade:
        _out(args, {"card": e.get("job_description")},
             f"  NOTE: {e['name']}'s job description still says G{_m.group(1)}. It is hand-written "
             f"prose with no generator, so it drifts the moment authority moves -- update it "
             f"(`UPDATE employees SET job_description=...`) or doctor will report card.authority")


@command("hr pause", "chair", "pause an employee", arg("employee"), arg("--reason", required=True))
def cmd_hr_pause(args, k):
    e = k.org.set_status(args.employee, "paused", args.reason)
    _out(args, e, f"{e['id']} -> {e['status']}")


@command("hr activate", "chair", "activate an employee", arg("employee"), arg("--reason", required=True))
def cmd_hr_activate(args, k):
    e = k.org.set_status(args.employee, "active", args.reason)
    _out(args, e, f"{e['id']} -> {e['status']}")


@command("hr review", "any", "an employee's record, computed from evidence", arg("employee"), mutates=False)
def cmd_hr_review(args, k):
    _out(args, k.org.review(args.employee))


@command("hr key", "chair", "issue an employee key for pull-mode sessions (replaces any previous key)",
         arg("employee"), arg("--revoke", action="store_true"))
def cmd_hr_key(args, k):
    if args.revoke:
        k.auth.revoke_employee_key(args.employee)
        _out(args, {"revoked": args.employee}, f"key revoked for {args.employee}")
        return
    key = k.auth.issue_employee_key(args.employee)
    _out(args, {"employee": args.employee, "key": key},
         f"{key}\nGive this to {args.employee}'s harness session as HOLON_KEY. It is shown once.")


@command("intake key", "chair", "issue (or revoke) a department's intake key: the Chair-key-free "
         "external intake, scoped to one department, one grade floor and one set of task classes",
         arg("dept"), arg("--floor", default="G1", help="the highest grade this key may file"),
         arg("--task-class", action="append", default=[], help="a task class it may file (repeat)"),
         arg("--revoke", action="store_true"))
def cmd_intake_key(args, k):
    if args.revoke:
        k.auth.revoke_intake_key(args.dept)
        _out(args, {"revoked": args.dept}, f"intake key revoked for {args.dept}")
        return
    k.org.dept(args.dept)  # a key for a department that does not exist would be a key for nothing
    key = k.auth.issue_intake_key(args.dept, floor=args.floor, task_classes=args.task_class)
    _out(args, {"dept": args.dept, "key": key, "floor": args.floor, "task_classes": args.task_class},
         f"{key}\nGive this to {args.dept}'s scanner as its intake key "
         f"(holon task add --intake-key <key>). It files work into {args.dept} only, "
         f"at floor {args.floor}. It is shown once.")


@command("intake list", "chair", "each department's intake key: its floor and its task classes, "
         "never the key itself", mutates=False)
def cmd_intake_list(args, k):
    rows = k.auth.intake_keys()
    _out(args, rows, "\n".join(f"{r['dept']:<24} floor {r['floor']}  classes: "
                               f"{', '.join(r['task_classes']) or 'any'}" for r in rows) or "no intake keys")


@command("emp list", "any", "employees", arg("--dept"), arg("--all", action="store_true", help="include retired"),
         mutates=False)
def cmd_emp_list(args, k):
    es = k.org.employees(args.dept, include_retired=args.all)
    _out(args, es, "\n".join(f"{e['id']}  {e['dept']:<14} {e['name']}, {e['title']} [{e['status']}] "
                             f"{','.join(e['roles'])}" for e in es) or "no employees")


@command("emp show", "any", "one employee", arg("employee"), mutates=False)
def cmd_emp_show(args, k):
    e = k.org.employee(args.employee)
    _out(args, e, f"{e['name']}, {e['title']} ({e['dept']}{', HOD' if e['is_head'] else ''}) [{e['status']}]\n"
                  f"roles: {', '.join(e['roles'])} · stages: {', '.join(e['stages'])} · driver: {e['driver']}"
                  f" · reports to: {e['reports_to'] or 'Chair'}\n\n{e['job_description']}")


@command("emp card", "any", "the identity card a harness injects into an employee's system prompt",
         arg("employee"), mutates=False)
def cmd_emp_card(args, k):
    card = k.identity(args.employee)
    _out(args, {"employee": args.employee, "markdown": card}, card)


# ── work ──────────────────────────────────────────────────────────────────
@command("task add", "intake", "add work (a root, or nested under --parent). The Chair acts directly; "
         "an intake key (G4) files into its own department only, at its floor",
         arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         # `text=True`: the body resolves this the way `--intent` is resolved (`_text_arg`), so
         # a value of `@/etc/passwd` is a FILE READ. The console refuses a file-resolvable
         # argument only if the manifest says so — an unmarked one let the browser read a file
         # into the work graph (the D-02 class, re-opened through this argument).
         arg("--acceptance", text=True, help="how done will be judged"),
         arg("--project", help="project ref, e.g. traj:<node>"),
         arg("--parent"), arg("--after", action="append", default=[], help="work this waits for (repeat)"),
         arg("--dept"), arg("--assign", help="employee id"), arg("--priority", type=int, default=3,
                                                                  choices=list(vocab.PRIORITIES)),
         arg("--task-class"), arg("--risk", default="normal", choices=list(vocab.RISKS)), arg("--workdir", path=True),
         arg("--due", type=_due, help="when this work is due, as ISO-8601 (YYYY-MM-DD or a full "
                                       "timestamp)"), arg("--max-attempts", type=int, default=2),
         arg("--lane", default="auto", choices=["auto", "fast", "full"],
             help="auto: the decision model picks; fast runs only if the kernel grades the work G0"),
         arg("--intake-key", help="G4: file with an intake key instead of the Chair's authority "
             "(scoped to one department, one grade floor, one set of task classes)"))
def cmd_task_add(args, k):
    intent = _text_arg(args.intent)
    if args.intake_key:
        # G4: the Chair-key-free external intake. The key files the work; it does not
        # approve, decide, or reach anything else. The kernel's own scoping checks run
        # inside intake_file, and each refusal names what was tried.
        t = k.intake_file(args.intake_key, args.title, intent, dept=args.dept,
                          task_class=args.task_class, risk=args.risk,
                          acceptance=_text_arg(args.acceptance), priority=args.priority)
        stage = k.work.stages(t["id"])
        _out(args, t, _line(t) + (f"\n  first stage: {stage[0]['stage']} {stage[0]['id']}" if stage else ""))
        return
    routed = k.route_dept(args.title, intent) if args.dept == "auto" else None
    lane, cls = k.intake_lane(args.title, intent, None if args.lane == "auto" else args.lane)
    t = k.work.add_work(args.title, intent, acceptance=_text_arg(args.acceptance),
                        project_ref=args.project, parent_id=args.parent, needs=args.after,
                        dept=routed["dept"] if routed else args.dept,
                        assignee=args.assign, priority=args.priority, source=vocab.CHAIR, task_class=args.task_class,
                        risk=args.risk, workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None,
                        due=args.due, max_attempts=args.max_attempts, lane=lane)
    stage = k.work.stages(t["id"])
    _out(args, {**t, "routing": routed, "classification": cls},
         _line(t) + f"\n  lane: {t['lane']}" + (f" (asked for {lane})" if t["lane"] != lane else "")
         + (f"\n  department: {routed['dept'] or 'executive (unsure)'}" if routed else "")
         + (f"\n  first stage: {stage[0]['stage']} {stage[0]['id']}" if stage else ""))


@command("task script", "employee", "a one-off script work: the kernel runs the command, with no body and no "
         "tokens; the approver its grade names must approve it before it runs",
         arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         arg("--command", shell=True, help="the command the kernel runs (no agent is woken); required"),
         arg("--dept", required=True, help="the department that owns it (it needs a reach and an approver)"),
         arg("--workdir", path=True, help="where the command runs; without one it runs in its run directory"),
         arg("--task-class"), arg("--risk", default="normal", choices=list(vocab.RISKS)),
         arg("--acceptance", text=True, help="how the result is judged"),
         arg("--write", action="append", default=[], help="a path the command writes (repeatable); a write "
              "outside the department's reach floors the approval at G3"))
def cmd_task_script(args, k):
    intent = _text_arg(args.intent)
    r = k.add_script_work(args.title, intent, args.command, dept=args.dept,
                          workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None,
                          task_class=args.task_class, risk=args.risk,
                          acceptance=_text_arg(args.acceptance), writes=list(args.write or []),
                          author=k.actor)
    w, a = r["work"], r["approval"]
    _out(args, r,
         _line(w) + f"\n  lane: script (the kernel runs the command; no body is woken)"
         + f"\n  grade: G{r['grade']}" + (f"\n  awaiting approval: {a['id']} — {r['approver']}" if a else "")
         + f"\n  reasons: {'; '.join(r['reasons'])}")


@command("task list", "any", "work nodes (or stages with --stages)", arg("--status"), arg("--project"),
         arg("--dept"), arg("--assignee"), arg("--stage", choices=list(vocab.STAGES)),
         arg("--stages", action="store_true", help="list stage nodes instead of work"),
         arg("--limit", type=int, default=50), mutates=False)
def cmd_task_list(args, k):
    dept_id = k.org.dept(args.dept)["id"] if args.dept else None
    ts = k.work.list(kind="stage" if (args.stages or args.stage) else "work", status=args.status, stage=args.stage,
                     project_ref=args.project, dept_id=dept_id, assignee=args.assignee, limit=args.limit)
    _out(args, ts, "\n".join(_line(t) for t in ts) or "nothing")


@command("task show", "any", "one work node: its pipeline, outputs, children and conversation", arg("task_id"),
         mutates=False)
def cmd_task_show(args, k):
    w = k.work
    t = w.work_of(args.task_id)
    stages = w.stages(t["id"])
    data = {"work": t, "stages": [{**s, "output": w.output(s["id"])} for s in stages],
            "children": w.children(t["id"]), "needs": w.needs(t["id"]), "messages": w.messages(t["id"]),
            "events": w.events(t["id"], limit=20)}
    if args.json:
        # the machine contract: the payload is unchanged, so this branch is not touched
        _out(args, data, None)
        return
    _out(args, data, _human_task_detail(t, w, data))


@command("task tree", "any", "the holarchy under a work node", arg("task_id"), mutates=False)
def cmd_task_tree(args, k):
    w = k.work

    def walk(node, depth):
        rows = [("  " * depth) + _line(node)]
        for c in w.children(node["id"]):
            rows += walk(c, depth + 1)
        return rows
    root = w.work_of(args.task_id)
    _out(args, {"root": root["id"]}, "\n".join(walk(root, 0)))


@command("task cancel", "chair", "cancel work and its open stages and children", arg("task_id"),
         arg("--note", required=True))
def cmd_task_cancel(args, k):
    _out(args, k.work.cancel(args.task_id, args.note), f"cancelled {args.task_id}")


@command("task supersede", "chair", "withdraw a finished result whose record no longer resolves (the remedy "
         "doctor's artifacts.dangling names: the work's history stays, its standing changes, its artifact "
         "pins are retired)", arg("task_id"), arg("--note", required=True))
def cmd_task_supersede(args, k):
    out = k.work.supersede(args.task_id, args.note)
    # the artifact pins the result made are retired with it, by the memory writer (law 3)
    for run_id in out["runs"]:
        k.memory.retire_artifacts(run_id)
    _out(args, out, f"superseded {args.task_id}'s result ({len(out['runs'])} run's pins retired)")


@command("task retry", "chair", "give failed work another execution attempt", arg("task_id"))
def cmd_task_retry(args, k):
    _out(args, k.work.retry(args.task_id), f"{args.task_id}: new execute stage queued")


@command("task replan", "chair", "queue a fresh plan stage", arg("task_id"), arg("--note"))
def cmd_task_replan(args, k):
    _out(args, k.work.replan(args.task_id, args.note or "chair replan"), f"{args.task_id}: new plan stage queued")


@command("task answer", "chair", "answer a planner's question", arg("task_id"), arg("text"))
def cmd_task_answer(args, k):
    _out(args, k.answer(args.task_id, args.text), f"{args.task_id}: answered; a new plan stage is queued")


def _plan_text(k, approval: dict) -> str:
    plan = k.work.plan_for_approval(approval["id"])
    body = plan["output"]["body"]
    steps = body.get("steps") or body.get("children") or []
    if isinstance(steps, list):
        steps = "\n".join(f"  {s if isinstance(s, str) else json.dumps(s, ensure_ascii=False)}" for s in steps)
    parts = [f"{approval['id']}  [{approval['status']}] {body['kind']}  {GRADE[approval['grade']]} → "
             f"{approval['approver']}  work={approval['parent_id']}  plan={plan['id']}  author={body.get('author') or '-'}",
             "why this grade: " + "; ".join(json.loads(plan["grade_reasons"] or "[]")),
             f"\nfindings:\n  {body.get('findings') or body.get('rationale')}", f"\nsteps:\n{steps}"]
    for key in ("writes", "external_effects", "assignee", "risks", "rollback", "estimate"):
        if body.get(key):
            parts.append(f"\n{key}: {body[key]}")
    return "\n".join(parts)


@command("plan queue", "any", "plans awaiting approval", arg("--approver", default=vocab.CHAIR,
                                                              help="chair | emp:<id> | all"), mutates=False)
def cmd_plan_queue(args, k):
    q = k.work.awaiting_approval(None if args.approver == "all" else args.approver)
    _out(args, q, "\n".join(f"{a['id']}  G{a['grade']} P{a['priority']} → {a['approver']:<10} {a['work_title']}"
                            for a in q) or "nothing awaiting approval")


@command("plan show", "any", "a plan awaiting (or past) approval: by approval, plan or work id", arg("ref"),
         mutates=False)
def cmd_plan_show(args, k):
    a = k.work.get(args.ref)
    if a["stage"] != "approve":
        a = k.work.resolve_approval(args.ref) if a["stage"] != "plan" else \
            (k.work.dependents(a["id"]) or [None])[0]
    _out(args, {"approval": a, "plan": k.work.plan_for_approval(a["id"])}, _plan_text(k, a))


@command("plan approve", "chair", "approve a plan (approval, plan or work id)", arg("ref"), arg("--note"),
         arg("--recurring", action="store_true",
             help="record this plan as a recurring template (it is how a decomposition with cron "
                  "children becomes one; an imported operation already records that, and enabling its "
                  "schedule is a separate decision: `holon schedule enable`)"))
def cmd_plan_approve(args, k):
    out = k.approve(args.ref, args.note, recurring=args.recurring)
    extra = f" ({len(out['children'])} sub-tasks created)" if out["children"] else ""
    _out(args, out, f"approved {out['approval']['id']}{extra}; work {out['work']['id']} -> {out['work']['status']}")


@command("plan reject", "chair", "reject a plan with what must change", arg("ref"), arg("--note", required=True))
def cmd_plan_reject(args, k):
    out = k.reject(args.ref, args.note)
    _out(args, out, f"rejected {out['approval']['id']}; work {out['work']['id']} -> {out['work']['status']}")


@command("plan grade", "chair", "regrade a pending plan (reroutes it)", arg("ref"),
         arg("grade", type=_grade,
             help="0-" + str(max(vocab.GRADE_NAMES)) + " or g0-g" + str(max(vocab.GRADE_NAMES))
                  + " (" + ", ".join(vocab.GRADE_NAMES[n] for n in sorted(vocab.GRADE_NAMES)) + ")"),
         arg("--note", required=True))
def cmd_plan_grade(args, k):
    a = k.regrade(args.ref, args.grade, args.note)
    _out(args, a, f"{a['id']} regraded to {GRADE[a['grade']]} → {a['approver']}")


@command("claim", "employee", "claim the next ready stage you may do (exit 3 if none)",
         AS, arg("--stage", choices=list(vocab.STAGES), help="only this stage (default: any of your roles' stages)"),
         arg("--driver", help="the harness driver to run the stage with; `holon drivers` lists them"),
         arg("--task", help="only this work or stage"))
def cmd_claim(args, k):
    me = _me(args, k, required=args.principal.kind != "chair")
    c = k.claim(args.stage, me, args.driver, args.task)
    if c is None:
        _out(args, {"claimed": None}, "nothing to claim")
        return NOTHING
    data = {"run_id": c.run["id"], "task_id": c.node["id"], "stage": c.node["stage"], "work_id": c.node["parent_id"],
            "brief_dir": str(c.brief_dir), "brief_md": str(c.brief_dir / "BRIEF.md"),
            "result_path": str(c.brief_dir / "result.json"), "lease_until": c.run["lease_until"], "token": c.token}
    _out(args, data, f"claimed {c.node['stage']} {c.node['id']} (work {c.node['parent_id']}): run {c.run['id']}\n"
                     f"read  {data['brief_md']}\nwrite {data['result_path']}\n"
                     f"then  HOLON_RUN_TOKEN={c.token} holon submit {c.run['id']}")


def _own_run(args, k, run_id: str) -> dict:
    run = k.work.get_run(run_id)
    p = args.principal
    if p.kind == "employee" and (run["employee_id"] != p.employee_id or (p.run_id and p.run_id != run_id)):
        raise PermissionError(f"run {run_id} is not yours")
    return run


# `--file` names a path the body reads (`_read`), so it carries the `path` marker: without it the
# console offered the browser a file read the fence exists to refuse.
@command("submit", "employee", "hand in a run's result (result.json, or --file)", arg("run_id"),
         arg("--file", path=True))
def cmd_submit(args, k):
    _own_run(args, k, args.run_id)
    env = json.loads(_read(args.file)) if args.file else None
    if env is None:
        # THE CLIENT READS ITS OWN RESULT, BECAUSE THE KERNEL CANNOT. Measured live 2026-11-23:
        # `result.json` is written by the agent user, mode 640, owned by the agent -- and `holon
        # tick` runs as the OPERATOR (the unit has no `User=`). So the kernel's own read raised
        # EACCES, `submit()` turned that into `{"_invalid_json": ...}`, and `_contract_breach`
        # recorded the run FAILED: 520 of 538 hand-ins (97%) were correct submissions recorded as
        # contract breaches, and the source of ~9 incidents a day.
        #
        # `isolation.py` already states the design: the broker "never reads a file on the caller's
        # behalf: file arguments travel inside the request, READ BY THE CLIENT AS THE AGENT." This
        # is that rule applied to the no-`--file` path, and it fixes the 520 EXISTING files as well
        # as new ones -- no sudo, no ACL sweep, no dependence on the operator's account.
        #
        # A missing or unparseable file still yields None, so the kernel's own path (and its
        # "[result unreadable]" log line) remains the fallback and the breach is still recorded.
        try:
            run = k.work.get_run(args.run_id)
            rj = k.home.run_dir(args.run_id) / "result.json"
            if run and rj.is_file():
                text = rj.read_text()
                parsed = json.loads(text) if text.strip() else None
                # An agent can read its own file; if it somehow cannot, fall through rather than
                # turn a permission surprise into a crash on the hand-in path.
                env = parsed if isinstance(parsed, dict) else None
        except (OSError, ValueError):
            env = None
    out = k.submit(args.run_id, env, defer=args.principal.kind == "employee")
    w = out.get("work") or {}
    msg = f"run {args.run_id} ({out['stage']}) ingested; work {w.get('id')} -> {w.get('status')}"
    if out.get("approval"):
        msg += f"\nplan graded {GRADE[out['approval']['grade']]} → {out['approval']['approver']}"
    if out.get("breach"):
        msg += "\ncontract breach: " + "; ".join(out["breach"])
    for p in (out.get("memory") or {}).get("promotions", []):
        msg += f"\nlesson promoted to {p['to']}: {p['item']}"
    _out(args, out, msg)


@command("whoami", "any", "who you are authenticated as, and the run you are in", mutates=False)
def cmd_whoami(args, k):
    p = args.principal
    data = {"principal": p.kind, "employee_id": p.employee_id, "run_id": p.run_id, "home": str(k.home.root)}
    if p.run_id:
        r = k.work.get_run(p.run_id)
        s = k.work.get(r["task_id"])
        data["stage"] = {key: s[key] for key in ("id", "stage", "parent_id", "title")}
        data["brief_md"] = str(k.home.run_dir(p.run_id) / "BRIEF.md")
    _out(args, data, f"{p.kind}" + (f" {p.employee_id}" if p.employee_id else "") + (f", run {p.run_id}" if p.run_id else ""))


@command("run show", "any", "a run and its stage", arg("run_id"), mutates=False)
def cmd_run_show(args, k):
    r = k.work.get_run(args.run_id)
    r.pop("token_hash", None)
    _out(args, {"run": r, "stage": k.work.get(r["task_id"]), "output": k.work.output(r["task_id"])})


@command("automation list", "any", "every automation on this machine, one row each, the native and the "
         "adopted tiers sorted together — the one call that answers 'what runs here?'",
         arg("--tier", choices=["native", "adopted"], help="only one tier"),
         arg("--dept", help="only one department's automations"),
         arg("--state", help="only rows in this state (on/off/active/inactive/failed/unknown)"),
         mutates=False)
def cmd_automation_list(args, k):
    from holon.execution import automations
    rows = automations.list_all(k, tier=args.tier, dept=args.dept, state=args.state)
    _out(args, rows, "\n".join(
        f"{r['ref']:<38} {r['tier']:<8} {r['backend']:<15} "
        f"{(r['cadence'] or '-'):<14} {r['state']:<8} "
        f"{(r['last_seen_at'] or r['last'] or '-')[:19]:<19} {r['title'] or ''}"
        for r in rows) or "no automations")


@command("automation show", "any", "one AUTOMATION in full, native or adopted: every row the estate "
         "records -- Holon schedules AND adopted systemd/timer units -- with its clock, its last "
         "outcomes, its event tail and where its log is read from. Use this when the thing that runs "
         "may not be a Holon schedule at all; `holon schedule show` is the same read restricted to "
         "Holon's own table, and takes the same ref",
         arg("ref"), mutates=False)
def cmd_automation_show(args, k):
    from holon.execution import automations
    r = automations.show(k, args.ref)
    if r["tier"] == "native":
        rows = [f"{r['ref']}  {r['kind']} '{r['cadence'] or ''}' {r['state']}",
                f"  title      {r['title']}",
                f"  next fire  {r['next'] or 'NEVER — this row cannot fire'}",
                f"  last fire  {r['last'] or 'never'}",
                f"  streak     {r['streak']}   missed {r['missed']}",
                f"  log        {r['log']}"]
        for d in r.get("dispatches") or []:
            rows.append(f"  {(d['spawned_at'] or '')[:19]}  {d['outcome'] or 'open':<10} {d['why'] or ''}")
    else:
        rows = [f"{r['ref']}  adopted ({r['backend']}) {r['state']}",
                f"  purpose    {r['purpose']}",
                f"  owner      {r['owner'] or '-'}   dept {r['dept'] or '-'}",
                f"  cadence    {r['cadence'] or '-'}",
                f"  observed   {r['last_seen_at'] or 'never — `automation reconcile` has not run'}",
                f"  log        {r['log']}"]
    for e in r.get("events") or []:
        if e.get("note"):
            rows.append(f"  {(e['ts'] or '')[:19]}  {e['note']}")
    _out(args, r, "\n".join(rows))


@command("automation adopt", "chair", "record a foreign automation (a systemd timer or a crontab entry) so "
         "the registry can see it, report on it, and disable it — it keeps its own clock",
         arg("--backend", required=True, choices=["systemd-user", "systemd-system", "crontab"]),
         arg("--unit", required=True, help="the unit name, or the cronline verbatim"),
         arg("--purpose", required=True, text=True, help="one line: why this exists"),
         arg("--dept", help="the department this belongs to"), arg("--owner", help="chair | emp:<id>"),
         arg("--cadence", help="its clock, if not readable from the unit"),
         arg("--health", help="a command whose exit is its health (optional)"))
def cmd_automation_adopt(args, k):
    from holon.execution import automations
    r = automations.adopt(k, backend=args.backend, unit=args.unit, purpose=args.purpose,
                          dept=args.dept, owner=args.owner, cadence=args.cadence, health=args.health)
    _out(args, r, f"{r['ref']} adopted ({args.backend}): {r['purpose']}")


@command("automation scan", "chair", "every foreign unit this machine has, registered or not: a dry run, "
         "because a purpose is a human's sentence", mutates=False)
def cmd_automation_scan(args, k):
    from holon.execution import automations
    rows = automations.scan()
    registered = _registered_keys(k)
    for r in rows:
        r["registered"] = f"{r['backend']}:{r['unit']}" in registered
    _out(args, rows, "\n".join(
        f"{'[adopted]' if r['registered'] else '[new    ]'} "
        f"{r['backend']:<13} {r['unit']:<44} {r['description'] or ''}"
        for r in rows) or "no foreign units found")


def _registered_keys(k) -> set:
    """What the registry already holds, in the same shape `scan` reports, so the two can be diffed."""
    from holon.execution import automations
    out = set()
    for r in automations.list_all(k, tier="adopted"):
        if r["backend"] == "crontab":
            continue  # a crontab row's unit is the cronline itself; `automation list` names it
        out.add(f"{r['backend']}:{r['ref'].split(':', 1)[-1]}")
    return out


@command("automation retire", "chair", "remove an adopted row: the inverse `adopt` never had, so a "
         "mistaken adoption was permanent and only a hand edit of the store could undo it",
         arg("ref", help="the adopted ref, e.g. sys:foo.timer"))
def cmd_automation_retire(args, k):
    from holon.execution import automations
    out = automations.retire(k, args.ref)
    _out(args, out, f"{out['ref']} retired (its history stays in the audit trail)")


@command("automation reconcile", "chair", "observe every adopted unit and write what was seen: the only "
         "writer of last_seen, because an agent cannot run systemctl and the registry must not claim "
         "what it has not looked at")
def cmd_automation_reconcile(args, k):
    from holon.execution import automations
    out = automations.reconcile(k)
    _out(args, out, f"observed {out['observed']} adopted automation(s); "
                    f"{out['unobservable']} could not be reached; "
                    f"cron daemon: {'running' if out['cron_daemon'] else 'NOT RUNNING'}")


@command("run log", "any", "a run's own log, head and tail with the elision named: the read that "
         "answers 'what actually happened?' without leaving the kernel",
         arg("run_id"), arg("--tail", type=int, default=200, help="lines of tail (default 200)"),
         arg("--head", type=int, default=40, help="lines of head, for the command and cwd (default 40)"),
         mutates=False)
def cmd_run_log(args, k):
    """There was no command that read a run's log.

    `run show` returns the row and its output and never opens `log_path`, and no verb in the
    registry reads a run's output — so an agent debugging a failure had to read `log_path` out of
    the row and then guess a filesystem read, which inside the isolation boundary it cannot do at
    all: the broker runs `cli.main` and nothing else.

    Head and tail rather than the whole file: the command and its cwd are at the top and the
    harness's own summary is at the bottom, which is what a reader needs. The elision is NAMED, so
    a reader never mistakes a truncated log for the whole one.
    """
    run = k.work.get_run(args.run_id)
    path = run.get("log_path")
    if not path:
        _out(args, {"run": args.run_id, "log": None, "why": "this run has no log path"},
             f"run {args.run_id} has no log path")
        return 0
    p = Path(path)
    if not p.exists():
        # Say which of the two it is. "No log" reads as "the run said nothing"; the truth here is
        # "the record was collected", which is a different fact and a different remedy.
        _out(args, {"run": args.run_id, "log": str(p), "why": "the log file is not there (collected, or never written)"},
             f"run {args.run_id}: the log {p} is not there (collected by gc, or never written)")
        return 1
    lines = p.read_text(errors="replace").splitlines()
    tail = lines[-args.tail:] if args.tail else []
    # THE TWO SLICES MUST NOT OVERLAP. `lines[:head]` and `lines[-tail:]` each run off their own end,
    # so a file shorter than head+tail was printed TWICE with no marker — measured on the live
    # instance: 587 of 713 run logs (82%, median 88 lines) are under the default 240, and a 4-line
    # log came back as 8. The head is clamped to what the tail leaves, so every line is shown once.
    head = lines[:max(0, min(args.head, len(lines) - len(tail)))]
    omitted = max(0, len(lines) - len(head) - len(tail))
    text = "\n".join(head + ([f"... [{omitted} lines omitted] ..."] if omitted else []) + tail)
    _out(args, {"run": args.run_id, "log": str(p), "lines": len(lines), "omitted": omitted,
                "failure_class": run.get("failure_class"),
                "failure_evidence": run.get("failure_evidence"), "text": text}, text)


@command("run heartbeat", "employee", "extend a run's lease on long work", arg("run_id"))
def cmd_run_heartbeat(args, k):
    _own_run(args, k, args.run_id)
    r = k.work.heartbeat(args.run_id)
    _out(args, {"run": r["id"], "lease_until": r["lease_until"]}, f"lease extended to {r['lease_until']}")


@command("run classify", "chair", "classify the failed runs' logs and write the cause on their rows "
         "(the Command Center's run ledger reads it)", mutates=True)
def cmd_run_classify(args, k):
    out = k.work.classify_failures()
    counts = ", ".join(f"{c}={n}" for c, n in sorted(out["classes"].items()))
    _out(args, out, f"{out['classified']} runs classified ({counts})")


@command("run finish", "kernel", "a supervisor hands a finished body in: salvage result.json, submit it, "
         "run the checks and the judge (CONTRACT §12)", arg("run_id"),
         arg("--exit", type=int, default=0, help="the body's exit code"))
def cmd_run_finish(args, k):
    out = k.finish_run(args.run_id, args.exit)
    _out(args, out, f"run {args.run_id} finished; work -> {(out.get('work') or {}).get('status')}")


@command("verify", "chair", "verify a result yourself", arg("task_id"), arg("verdict", choices=["pass", "fail"]),
         arg("--note", required=True))
def cmd_verify(args, k):
    out = k.verify(args.task_id, args.verdict, args.note)
    _out(args, out, f"{out['work']['id']} -> {out['work']['status']}")


@command("dispatch", "kernel", "claim a stage for an employee and run its harness driver", AS,
         arg("--stage", choices=list(vocab.STAGES)), arg("--task"), arg("--schedule", help=argparse.SUPPRESS),
         arg("--dispatch-id", help=argparse.SUPPRESS),
         arg("--prepare", action="store_true", help="claim and write the brief, policy.json and the run "
             "token, and print them as JSON without running the body (an external supervisor runs it; "
             "CONTRACT §12)"),
         arg("--runs-as-agent-user", action="store_true", help="the supervisor's promise: it runs the body as "
             "the isolated agent user through the runner. Required with --prepare under isolation"))
def cmd_dispatch(args, k):
    if not args.as_:
        raise UsageError("--as <emp_id> is required")
    if args.prepare:
        if k.isolation and not args.runs_as_agent_user:
            raise PermissionError("--prepare under isolation needs --runs-as-agent-user: a supervisor that "
                                  "runs the body as itself defeats the trust boundary (CONTRACT §12)")
        out = k.prepare_dispatch(args.as_, args.stage, args.task)
        if out is None:
            _out(args, {"prepared": None}, f"nothing to do for {args.as_}")
            return NOTHING
        _out(args, {"prepared": out}, f"{out['stage']} prepared: run {out['run']} (finish with `holon run finish`)")
        return
    try:
        out = k.dispatch(args.as_, args.stage, args.task, dispatch_id=args.dispatch_id)
    except Exception as e:
        # A DISPATCH THAT DIED IS A ROW, not a traceback in a log nobody reads. Measured live
        # 2026-11-12: a dispatch died 246 times in an hour with every guard green -- the clock
        # ticked, every schedule read live, the doctor was silent, and the only evidence was a
        # line in `execution/runtime/dispatch.log`, which had no consumer at all. The heartbeat
        # writes the dispatch before it spawns this child, so the row already exists: this is
        # where it learns how it ended.
        k.record_dispatch(args.dispatch_id, "crashed", f"{type(e).__name__}: {e}")
        if args.schedule:
            k.schedules.record_outcome(args.schedule, False)
        raise
    if args.schedule:
        k.schedules.record_outcome(args.schedule, True)
    # A REFUSAL TAKEN HERE IS A WAKE THAT FIRED AND DID NOTHING, and this is the path the BROKER
    # takes. `holon tick` runs with `foreground=False`, so it does not call `dispatch` itself -- it
    # calls `_spawn_dispatch`, and THIS child decides and records the refusal. A `skipped:` event
    # written only in the tick's foreground branch is therefore never written in production:
    # MEASURED 2026-11-24, 118 refused wakes and 0 events after the broker restarted with that
    # branch in place. The doctor's `schedule.skipping` counts `skipped:` events, so the stall it
    # exists to report stayed invisible on the one path that runs unattended.
    if args.schedule and isinstance(out, dict) and out.get("dispatched") is False:
        k.work._event("schedule", args.schedule, None, None,
                      f"skipped: {out.get('why') or 'the dispatch was refused'}", actor="kernel")
    if out is None:
        _out(args, {"dispatched": None}, f"nothing to do for {args.as_}")
        return NOTHING
    w = out.get("work") or {}
    _out(args, out, f"{out.get('stage')} run done; work {w.get('id')} -> {w.get('status')}")


@command("dispatches", "any", "the dispatch ledger: what every dispatch did, and why it refused",
         arg("--limit", type=int, default=20, help="how many rows (default 20)"),
         arg("--dept", help="only this department"), mutates=False)
def cmd_dispatch_list(args, k):
    # The read side of the ledger the heartbeat writes. Before it, the outcome of a dispatch
    # was a line in `execution/runtime/dispatch.log` with no consumer: the clock ticked, the
    # schedules read live, the doctor was silent, and 246 silent crashes in an hour appeared
    # nowhere. This is the surface a person (or a harness, through MCP) asks.
    #
    # It is `dispatches` and not `dispatch list`: the registry's families are either one
    # word or two, never both (`holon dispatch` already claims the first), and argparse
    # refuses a parser that answers to both names.
    rs = k.dispatches(limit=args.limit, dept=args.dept)
    # A dispatch's outcome is written when it CLAIMS, and a dispatch still in flight -- or one
    # that died before it could write anything -- has NO outcome yet. Those are exactly the rows
    # a person runs this command to see, so the format cannot assume one: `None:<10` raises
    # TypeError, and the command dies in the state it exists for.
    _out(args, rs, "\n".join(
        f"{r['spawned_at'][:19]}  {r['dept'] or '?':<16} {r['employee'] or '?':<12} "
        f"{r['stage'] or '?':<9} {(r['outcome'] or 'pending'):<10} {r['why'] or ''}" for r in rs)
        or "no dispatch has been recorded yet")


@command("tick", "kernel", "self-healing sweep, feedback-loop triggers, due schedules (call from any timer)",
         arg("--foreground", action="store_true"))
def cmd_tick(args, k):
    out = k.tick(foreground=args.foreground)
    if out.get("busy"):
        # Another tick holds the lock: say so plainly. The next timer fires in two minutes and
        # a skipped tick is normal — silence here would read as a tick that did nothing.
        _out(args, out, "another tick is running; this one was skipped")
        return
    _out(args, out, f"swept {len(out['swept'])} expired leases; {len(out['triggered'])} triggers; "
                    f"fired {len(out['fired'])} schedules"
                    # A tick that reached its spawn bound deferred script work, and a summary
                    # without it reads as a drained board. Measured: the sweep was one unbounded
                    # query, so "fired 0 schedules" over a saturated tick was indistinguishable
                    # from a quiet one -- the shape this file has spent a dozen rounds removing.
                    + (f"; {out['script_deferred']} SCRIPT STAGE(S) DEFERRED (spawn bound)"
                       if out.get("script_deferred") else "")
                    + (f"; {len(out['trigger_failures'])} LOOP(S) RAISED: "
                       f"{', '.join(out['trigger_failures'])}" if out.get("trigger_failures") else "")
                    # A TRIGGER THAT HELD SOMETHING MUST SAY SO, NOT JUST BE COUNTED. The summary
                    # printed "N triggers" and nothing else, so a loop that returned a decision
                    # and a reason -- `_probation_reviews` now returns `probation_rejected` for a
                    # confirmation the head already rejected -- produced a line indistinguishable
                    # from a tick that did nothing. MEASURED 2026-11-24: the loop was holding two
                    # employees and the only surface that could have said so was counting them.
                    # This is clause 5 in the small: a refusal nobody is told about is a refusal
                    # that did not happen.
                    + _trigger_notes(out.get("triggered")))


def _trigger_notes(triggered) -> str:
    """The notes carried by triggered items, as one clause of the tick summary.

    Only items that NAME something are listed: a trigger that opened work already appears on
    the board under its own title, while a trigger that HELD -- a rejected proposal not
    re-asked, a proposal parked -- has no other surface. Capped, because one tick may hold
    many and the summary is one line.
    """
    notes = []
    for t in triggered or []:
        if not isinstance(t, dict):
            continue
        note = t.get("note")
        if not note:
            continue
        who = t.get("probation_rejected") or t.get("ref") or t.get("id") or ""
        notes.append(f"{who}: {note}" if who else str(note))
    if not notes:
        return ""
    shown = "; ".join(notes[:3])
    more = len(notes) - 3
    return f"; HELD {len(notes)} ({shown}{f' and {more} more' if more > 0 else ''})"


@command("schedule add", "chair", "when an employee wakes (wake) or a recurring plan fires (recurring): a wake schedule is what dispatches a body at all",
         AS, arg("--kind", required=True, choices=list(vocab.SCHEDULE_KINDS)), arg("--cron", required=True,
                                                                                 help="5-field cron, UTC"),
         arg("--stage", choices=list(vocab.STAGES), help="wake: only this stage"),
         arg("--plan", help="recurring: the plan approved with --recurring"))
def cmd_schedule_add(args, k):
    row = k.schedules.add(args.kind, args.cron, employee_id=args.as_, stage=args.stage, template_id=args.plan)
    _out(args, row, f"{row['id']}  {row['kind']} '{row['cron']}' next {row['next_run_at']}")


@command("operation add", "chair", "a recurring job, in the cheapest lane that does it reliably (script, fast, full); "
         "the classifier enforces the lane, and with no decision model configured the lane is full and the "
         "approver reads why; the operation goes to its approver", arg("title"),
         arg("--intent", required=True, text=True, help="what each firing does: text, '-' for stdin, or @file"),
         arg("--dept", required=True),
         arg("--cron", help="5-field cron, e.g. '0 7 * * *'; or --on for an event trigger"),
         arg("--on", metavar="event:<pattern>", help="fire on events instead of a cron: the runtime that sees "
             "a matching event fires it (`holon operation fire`), once per cooldown; Holon never matches events"),
         arg("--lane", choices=list(vocab.LANES), help="default: the classifier's"),
         arg("--command", shell=True, help="the script lane: a command the kernel runs (no agent)"),
        arg("--entrypoint", metavar="<dept>:<name>",
            help="the script lane ADDRESSED through [dept.<slug>]: resolves the declared entry "
                 "point and stays inside its scope fence. Prefer this to --command -- measured "
                 "2026-11-16, 4 live operations named a declared entry point by absolute path, "
                 "so one piece of work had two addresses and only the un-governed one ran"),
         arg("--steps", text=True, help="the operation's own steps as a JSON list: each item a kind from the "
             "vocabulary (script|shell|call|sleep run by the kernel, agent wakes a body, "
             "branch_one|branch_all a conditional edge) with its command and its edges; "
             "'-' for stdin, or @file"),
         arg("--rubric", action="append", default=[], help="a criterion each result is judged on (repeat)"),
         arg("--why", help="required for a costlier lane than the classifier's, or an agent for a deterministic job"),
         arg("--deliver", action="store_true", help="send each result to the Chair through [notify] (a digest)"),
         arg("--workdir", path=True), arg("--task-class"), arg("--risk", default="normal", choices=list(vocab.RISKS)),
         arg("--project"))
def cmd_operation_add(args, k):
    # --entrypoint resolves a DECLARED address to the command the kernel runs, so an
    # operation and a hand-run share one address and one scope fence. Two operations
    # naming the same script two ways is the duplicate-address defect this closes.
    command = args.command
    if getattr(args, "entrypoint", None):
        if command:
            raise SystemExit("holon: --entrypoint and --command are two addresses for one "
                             "command; pass one")
        try:
            slug, _, name = args.entrypoint.partition(":")
            if not slug or not name:
                raise ValueError("expected <dept>:<name>")
            ep = k.dept_entrypoint(slug, name)
        except (LookupError, ValueError) as exc:
            raise SystemExit(f"holon: {exc}")
        if not ep["exists"]:
            raise SystemExit(f"holon: {slug}:{name} is declared but its script is missing: "
                             f"{ep['path']}")
        command = ep["path"]
    a = k.add_operation(args.title, _text_arg(args.intent), dept=args.dept, cron=args.cron, event=args.on,
                      lane=args.lane,
                      command=command, rubric=args.rubric, why=args.why, task_class=args.task_class,
                      workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None,
                      risk=args.risk, project_ref=args.project, deliver=args.deliver, steps=_steps_arg(args.steps))
    plan = k.work.plan_for_approval(a["id"])
    # Who signs: the chain's answer, named. "goes to its approver" without the name is what made a
    # routed approval read as a request to the operator (the audit's finding 3, 2026-11-14).
    appr = k.work.pending_approval(a["id"])
    who = appr["approver"] if appr and appr.get("approver") else "chair"
    who_name = k.org.employee(who.removeprefix("emp:"))["name"] if who.startswith("emp:") else who
    # The caller gets the WORK id back, not only the approval: the schedule does not exist until the
    # approval applies (`_apply_operation`), so a schedule id cannot be returned here — but the work
    # id can, and `operation list` carries it, which is what makes "create then inspect" one call
    # instead of a list-and-grep.
    _out(args, {"approval": a, "plan": plan, "work": a["id"]},
         _plan_text(k, a) + f"\n\nThe approver is {who} ({who_name}). On approval the schedule starts.")


@command("operation fire", "kernel", "fire an event operation: the runtime that saw a matching event calls this "
         "(once per cooldown, with the payload on the work)", arg("schedule_id"),
         arg("--payload", help="what the event carried, taken literally: never a file reference — a runtime "
             "relaying channel text MUST NOT let that text name a path. Use --payload-file for a file the "
             "runtime itself chose"),
         arg("--payload-file", path=True, help="read the payload from this file (the runtime's own choice of path)"))
def cmd_operation_fire(args, k):
    payload = args.payload
    if args.payload_file:
        payload = _read(args.payload_file)
    out = k.fire_routine(args.schedule_id, payload)
    sk = out.get("skipped")
    _out(args, out, f"skipped: {sk}" if sk else f"work {out.get('recurring_work')} fired")
    if sk:   # H-13: a skip is not a firing; runtimes count them (CONTRACT §13)
        return NOTHING


# The keys the importer reads as an operation field. Everything else the protocol carries
# is provenance: read, recorded, never silently dropped (M1, the 2026-10-20 bridge plan).
_READ_KEYS = ("name", "schedule", "description", "no_agent", "script", "deliver", "status")
# R-1, the relevance rule's runtime half (the Chair's ruling, 2026-10-23). A protocol that
# declares where its work runs is answering "is this job this organization's?", and these answers
# mean no: the clock and the data live on a box this kernel does not serve (`vps`, `remote`, a
# systemd unit elsewhere), or the work is a person's (`manual`). Mechanism only — no product is
# named (law 2); the kernel's own drivers and the kernel itself never match, so a job that Holon
# does serve is never fenced. Measured live: exactly the two that had to be cancelled.
_FOREIGN_RUNTIME_RE = re.compile(r"^(vps|remote|manual|systemd|off-host|elsewhere|external)\b", re.I)
# The keys that are the operation's *protocol* rather than its metadata: they become the
# operation's playbook (a versioned protocol with a rubric), not prose in the intent.
_PROTOCOL_KEYS = ("skills", "enabled_toolsets")


def legacy_cron(path: Path) -> dict:
    """A legacy cron-job protocol (`cron-jobs/<job>.md`: YAML-ish frontmatter and a markdown body)
    as operation fields. The frontmatter subset those files use: `key: value`, quoted values, indented
    continuation lines, and `- item` lists.

    **Nothing is silently dropped** (M1). The importer read 7 of the 33 fields the 62
    venture protocols carry; the other 26 were discarded, and the loss that mattered was
    `skills` — every protocol carries it, and without it "run the resume-system skill
    on this input" became "summarise the inbox", a different job imported as the same
    one. So every key the protocol carries is now read and recorded, in three places:

    - the fields the kernel has a home for become operation fields (`skills` and
      `enabled_toolsets` are the operation's protocol, and an operation already carries a
      **playbook** — versioned, rubric-bearing, refined by the kernel's own loop);
    - everything else is written into the operation's intent as a provenance line, so a
      reader can see exactly what the protocol said and a later mechanism can read it;
    - and `provenance` names every key read, so a test can assert that none was lost.
    """
    text = path.read_text()
    meta: dict = {}
    body = text
    if text.startswith("---\n") and "\n---" in text[4:]:
        end = text.index("\n---", 4)
        key = None
        for line in text[4:end].splitlines():
            if line.startswith(("  ", "\t")) and key and not line.strip().startswith("- "):
                meta[key] = f"{meta[key]} {line.strip()}".strip()
            elif line.strip().startswith("- ") and key:
                meta[key] = (meta[key] if isinstance(meta[key], list) else []) + [line.strip()[2:].strip().strip("\"'")]
            elif ":" in line and not line.startswith(" "):
                key, v = line.split(":", 1)
                key, meta[key.strip()] = key.strip(), v.strip().strip("\"'")
        body = text[end + 4:].lstrip("\n")
    pool = path.resolve().parent.parent
    script = None
    if str(meta.get("no_agent")).lower() == "true" and meta.get("script"):
        script = pool / "scripts" / meta["script"]  # the pool's copy is canonical; lint flags it if missing
    title = meta.get("name") or path.stem
    skills = [s for s in (meta.get("skills") or []) if s] if isinstance(meta.get("skills"), list) \
        else ([meta["skills"]] if meta.get("skills") else [])
    toolsets = [s for s in (meta.get("enabled_toolsets") or []) if s] \
        if isinstance(meta.get("enabled_toolsets"), list) else ([meta["enabled_toolsets"]] if meta.get("enabled_toolsets") else [])
    # the provenance line: every key the protocol carried, so nothing is lost
    carried = {k: v for k, v in meta.items() if k not in _READ_KEYS}
    # the protocol line: the operation's *protocol* — the skills it runs and the tools it may
    # use. It is the first thing the operation's playbook says, so a body that loads the
    # playbook knows which skills are the protocol and which tools it may reach.
    protocol = ""
    if skills or toolsets:
        protocol = ("\n\n**Protocol.** This operation runs the "
                    + (", ".join(f"`{s}`" for s in skills) if skills else "no named skill")
                    + ("; it may use " + ", ".join(f"`{t}`" for t in toolsets) if toolsets else "")
                    + ". Load them before the work; they are the protocol, not a suggestion.")
    provenance = (f"\n\n---\nimported from `{path}`\n"
                  "THIS PROTOCOL'S TEXT IS A COPY, taken when the operation was imported. "
                  "THE FILE IS AUTHORITATIVE: the copy does not change when the file does, so a "
                  "body that needs the current protocol reads the file. `holon operation import` "
                  "again refreshes the copy, and the lint's `ref.drift` says when it has not.\n"
                  + "".join(f"{k}: {json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v}\n"
                            for k, v in sorted(carried.items())))
    intent = ((meta.get("description") or "") + protocol + "\n\n" + body.strip() + provenance)[:20000].strip()
    return {"title": title, "cron": meta.get("schedule", ""),
            "intent": intent,
            "command": (f"python3 {script}" if str(script).endswith(".py") else str(script)) if script else None,
            "deliver": bool(meta.get("deliver")), "workdir": str(pool),
            # Absence is not a declaration of pause. A protocol that names `status: paused` is
            # honoured (that is a declaration); a protocol that says nothing is active, because the
            # operator is asking the kernel to import it. Measured 2026-10-21 on the real corpus:
            # every protocol in the only importable pool declares no `status` at all, so the old
            # default (`!= "active"`) silently dropped every one of them, and the apply's
            # `except …: continue` reported `operations: 0` beside `protocols: 4`.
            # `superseded` was the omission beside that rule: measured 2026-10-23 across the
            # corpus, 29 of 62 protocol files declare `status: superseded` and every one of them
            # imported as live, because the value was absent from this tuple. `quant-trading`'s
            # two (`monthly-retrain`, `weekly-reconciliation`) have no operation in the live registry
            # at all, so the import would have bought bodies for work the live system dropped.
            # Quoting is not a factor: the front-matter reader above strips both quote
            # kinds, so a `paused` or a `superseded` reached this tuple already normalized.
            "paused": str(meta.get("status", "active")).strip().strip("'").lower()
                      in ("paused", "superseded", "decommissioned", "disabled", "off",
                          "retired", "archived", "false", "no", "0"),
            "source": str(path),
            "skills": skills, "enabled_toolsets": toolsets,
            "provenance": {"source": str(path), "fields": dict(carried), "dropped": []},
            # R-1 (the Chair's ruling, 2026-10-23): a proposal comes from relevance to THIS
            # organization, not from the bare existence of a legacy system's protocol files. The
            # declaration that matters is the protocol's own: when it names a runtime this kernel
            # does not serve — `runtime: vps-systemd`, `runtime: manual`, `runtime: <other box>` — the
            # job's data, its clock and its people live on a system the organization neither owns
            # nor can reach, and importing it schedules work nothing here can do. (These two were
            # measured live: a legacy pool's trading monitor and its weekly reconciliation.) The
            # runtime is a field the importer reads and preserves but never judged; now it judges.
            #
            # The workdir is NOT the discriminator, and it was wrong to think so: an imported
            # department's scope roots ARE the pool's own directories (ventures.venture_import), so a
            # pool outside the instance is the normal, correct case. The refusal is the declaration,
            # not the location.
            "foreign_runtime": _FOREIGN_RUNTIME_RE.search(str(meta.get("runtime") or "")) is not None}


@command("operation import", "chair", "propose operations from legacy cron-job protocols (cron-jobs/*.md); a dry "
         "run unless --apply", arg("files", nargs="+", path=True), arg("--dept", required=True),
         arg("--apply", action="store_true", help="create the operation proposals (each goes to its approver)"))
def cmd_operation_import(args, k):
    rows = []
    for f in args.files:
        r = legacy_cron(Path(f).expanduser())
        # R-1's prediction: the relevance refusal is named in the SURVEY, not only on the apply. A
        # dry run that prints a clean line for a file the apply would drop is the silence this
        # command already carried twice (a paused protocol reported as imported; a script-lane
        # refusal invisible until --apply). The rule is the importer's; this is its forecast.
        if r["foreign_runtime"]:
            r["error"] = ("refused: this job declares a runtime this kernel does not serve "
                          f"(`runtime: {r['provenance']['fields'].get('runtime')}`), so its data and its "
                          "clock live on another system. A proposal comes from relevance to this "
                          "organization — the job's own terms, an objective or a decomposition — not "
                          "from the existence of a legacy system's protocol files. Declare the kernel's "
                          "runtime, or drop `runtime:`, and it imports as this organization's own")
        elif args.apply and not r["paused"]:
            try:
                a = k.add_operation(r["title"], r["intent"], dept=args.dept, cron=r["cron"], command=r["command"],
                                  workdir=r["workdir"], deliver=r["deliver"], strict=False, imported=True)
                r.update(approval=a["id"], approver=a["approver"], grade=a["grade"])
            except (ValueError, LookupError) as e:
                r["error"] = str(e)
        rows.append({k_: v for k_, v in r.items() if k_ != "intent"})
    _out(args, rows, "\n".join(f"{'paused ' if r['paused'] else ''}{r['title']:<36} `{r['cron']}` "
                               f"{'script: ' + r['command'] if r['command'] else 'agent'}{' deliver' if r['deliver'] else ''}"
                               + (f"  -> {r['approval']} ({r['approver']}, G{r['grade']})"
                                  + (", starts OFF: outside-reach import, enable per job" if r.get("grade", 0) >= 3
                                     else ", starts on approval") if r.get("approval") else "")
                               + (f"  !! {r['error']}" if r.get("error") else "") for r in rows))


@command("operation list", "any", "operations: lane, schedule, firings and outcomes", mutates=False)
def cmd_operation_list(args, k):
    rs = k.operations()
    # The row leads with the id a caller can pass to the next command. It used to lead with the same
    # id under the key `schedule`, with no `id` at all — so an agent that had just created an
    # operation had no handle to name it by, and had to list-and-grep to find its own work.
    _out(args, rs, "\n".join(f"{r['id']}  {'on ' if r['enabled'] else 'off'} {r['lane']:<6} {r['cron']:<14} "
                             f"{r['title']}  ({r['fired']} fired, {r['done']} done, {r['failed']} failed)"
                             for r in rs) or "no operations")


@command("smoke", "chair", "RUN the smoke checks: the infrastructure each department runs on ([smoke]); a "
         "critical failure blocks that department's agents. This re-runs them and writes the cache (~50s), "
         "so reach for it when you need a fresh reading -- `holon doctor` reports the same verdicts from the "
         "cache in under a second, and is the better answer to 'is this instance healthy'",
         arg("--dept"), arg("--cached", action="store_true", help="the last results, if fresh"))
def cmd_smoke(args, k):
    # **`--cached` HONOURS `--dept` TOO.** The cached branch read `smoke_results()`, which takes
    # only a freshness age and returns every department's rows -- so `--cached --dept X` accepted
    # the flag, dropped it, and answered about the whole instance with no hint the filter was
    # ignored. Measured 2026-11-16: rows for `alpha` and `beta`, `smoke --cached --dept alpha`
    # → both, identical to the no-dept call, while the fresh path (`run_smoke(args.dept)`) does
    # filter. Two branches of one flag disagreeing is the defect; the answer an operator gets is
    # about their instance rather than their department, which is the wrong answer to the
    # question they asked.
    if args.cached:
        rs = k.smoke_results()
        if args.dept:
            rs = [r for r in rs if r.get("dept") == args.dept]
    else:
        rs = k.run_smoke(args.dept)
    # A RETIRED CHECK PRINTS AS RETIRED, NOT AS A FAILURE. `ok` is None for one the operator marked
    # gone, and the old line tested `if r['ok']` -- so None read as falsy, printed `warn` or `FAIL`,
    # and counted in `bad`. The operator's whole complaint was that dead checks and live faults were
    # indistinguishable, and the printer was reproducing it on the very change meant to fix it.
    def _verdict(r):
        if r.get("retired"):
            return "retrd"
        return "ok  " if r["ok"] else ("FAIL" if r["critical"] else "warn")

    bad = [r for r in rs if r["ok"] is False]
    _out(args, rs, "\n".join(f"{_verdict(r)} {r['dept'] or 'org':<12} {r['name']} ({r['seconds']}s)"
                             + ("" if r["ok"] else f"\n     {r['tail'][-300:]}")
                             for r in rs) or "no smoke checks ([smoke] in holon.toml)")
    return 1 if any(r["critical"] for r in bad) else 0


@command("objective add", "chair", "an objective: decomposed into work and operations, reviewed against its key results "
         "until they are met", arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         arg("--dept", required=True), arg("--key-result", action="append", default=[], dest="key_results",
                                           help="a measurable result that says the objective is met (repeat)"),
         arg("--project"), arg("--workdir", path=True))
def cmd_objective_add(args, k):
    o = k.add_objective(args.title, _text_arg(args.intent), dept=args.dept, key_results=args.key_results,
                        project_ref=args.project,
                        workdir=str(Path(args.workdir).expanduser().resolve()) if args.workdir else None)
    _out(args, o, _line(o) + f"\n  first stage: {k.work.stages(o['id'])[0]['stage']}")


@command("objective show", "any", "an objective's dashboard: key results, its work, its operations and their playbooks",
         arg("objective_id"), mutates=False)
def cmd_objective_show(args, k):
    text = k.objective_dashboard(args.objective_id)
    _out(args, {"objective": args.objective_id, "dashboard": text}, text)


@command("playbook list", "any", "playbooks: each operation's and task class's protocol and rubric, with its version",
         arg("--dept"), mutates=False)
def cmd_playbook_list(args, k):
    from holon.capabilities import playbooks
    rows = []
    for d in k.org.depts():
        if args.dept and d["slug"] != args.dept:
            continue
        for name in k.skills.names(d["slug"]):
            pb = playbooks.read(k.skills, d["slug"], name)
            if pb and pb["layer"].startswith("dept:"):
                ev = k.playbook_evidence(name, d["id"], pb["version"])
                rows.append({"dept": d["slug"], "name": name, "version": pb["version"], "criteria": len(pb["rubric"]),
                             "runs_on_version": ev["runs"]})
    _out(args, rows, "\n".join(f"{r['dept']:<12} {r['name']:<40} v{r['version']}  {r['criteria']} criteria, "
                               f"{r['runs_on_version']} runs on this version" for r in rows) or "no playbooks")


@command("playbook show", "any", "a playbook: its protocol, rubric, and the evidence its next refinement will read",
         arg("name"), arg("--dept", required=True), mutates=False)
def cmd_playbook_show(args, k):
    from holon.capabilities import playbooks
    pb = playbooks.read(k.skills, args.dept, args.name)
    if not pb:
        # `NotFound`, not a bare `LookupError`: it is the class the SERVICE layer raises for the
        # same event ("no task", "no run", "no schedule", "no department"), and `main()` answers
        # it with `{"error": "NotFound"}`. Four sites in this file raised `LookupError`, so an
        # agent branching on the class read "no playbook" and "no task" as two different failures
        # when they are one. `NotFound` subclasses `LookupError`, so the exit code (1) and the
        # catch-all bucket are unchanged -- only the name an agent reads.
        from holon.execution.work import NotFound
        raise NotFound(f"no playbook {args.name} in {args.dept}")
    ev = k.playbook_evidence(args.name, k.org.dept(args.dept)["id"], pb["version"])
    history = [e for e in k.work.events(f"@{args.dept}/{args.name}", limit=20)]
    text = (f"{args.name} v{pb['version']} ({pb['layer']})\n\n{pb['protocol']}\n\nRubric:\n"
            + "\n".join(f"- {c}" for c in pb["rubric"])
            + f"\n\nOn v{pb['version']}: {ev['runs']} runs, {ev['done']} done, {ev['failed']} failed, "
            f"{len(ev['verify_fails'])} verifier failures, {len(ev['disagreements'])} judge/verifier disagreements\n"
            + "".join(f"  {x['criterion'][:80]}: mean p={x['mean']:.2f} over {x['n']}\n" for x in ev["criteria"])
            + "\nHistory:\n" + "".join(f"  {e['ts'][:16]} {e['from_status'] or ''}->{e['to_status']} {e['note'] or ''}\n"
                                       for e in history))
    _out(args, {**pb, "evidence": ev, "history": history}, text)


@command("classify", "employee", "ask the decision model which lane a job needs (script, fast, full)",
         arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"), arg("--command", shell=True),
         mutates=False)
def cmd_classify(args, k):
    c = k.classify(args.title, _text_arg(args.intent), args.command)
    _out(args, c, f"lane: {c['lane'] or 'unsure (full)'}" + (
        f" ({c['confidence']:.0%}; external effects p={c['external_p']})" if c["source"] == "classifier"
        else f" (classifier {c['source']}{': ' + c['error'] if c.get('error') else ''})"))


@command("post-execute", "kernel", "run a handed-in result's machine checks and rubric judge (the heartbeat spawns "
         "this)", arg("work_id"))
def cmd_post_execute(args, k):
    out = k.post_execute(args.work_id)
    _out(args, out, f"{args.work_id}: " + (f"-> {out['work']['status']}" if out.get("work") else str(out or "nothing held")))


@command("run-script", "kernel", "run a ready script-lane stage (the heartbeat spawns this)", arg("stage_id", nargs="?"))
def cmd_run_script(args, k):
    out = k.run_script(args.stage_id)
    if out is None:
        _out(args, {"ran": None}, "no script stage ready")
        return NOTHING
    w = out.get("work") or {}
    _out(args, out, f"script run done; work {w.get('id')} -> {w.get('status')}")


@command("schedule list", "any", "schedules", mutates=False)
def cmd_schedule_list(args, k):
    rows = k.schedules.list()
    _out(args, rows, "\n".join(f"{r['id']}  {r['kind']:<9} '{r['cron']}' {'on ' if r['enabled'] else 'off'} next "
                               f"{r['next_run_at']} {r['employee_id'] or r['template_id']}"
                               + (f" stage={r['stage']}" if r["stage"] else "") for r in rows) or "no schedules")


@command("schedule show", "any", "one HOLON SCHEDULE in full -- its row, its next fire, its last fire, and the last "
         "outcomes it produced: the single-target read that 'why didn't my job run?' needs. Restricted "
         "to Holon's own schedule table; `holon automation show` covers adopted systemd and timer "
         "units too, for the same ref",
         arg("schedule_id"), arg("--dispatches", type=int, default=5,
                                 help="how many recent dispatches to include (default 5)"), mutates=False)
def cmd_schedule_show(args, k):
    """The one read an agent needs to answer "why didn't my job run?".

    There was none. `schedule` was {add, list, enable, cron, disable}: no `show`, and `list` takes
    no filter. So the answer cost a full 87-row dump plus a client-side grep, and the dispatch
    ledger could only be filtered by `--limit/--dept`, never by the schedule the caller cared about.
    """
    s = k.schedules.get(args.schedule_id)  # raises NotFound with the id in the message
    row = dict(s)
    # The name the operator reads. A schedule points at a plan or an employee, and the raw id is
    # not the thing a person recognises; the title is on the plan's parent work.
    title, command, workdir, work_id = None, None, None, None
    if row.get("template_id"):
        try:
            plan = k.work.get(row["template_id"])
            work_id = plan["parent_id"]
            title = k.work.get(work_id)["title"]
            body = (k.work.output(row["template_id"]) or {"body": {}})["body"]
            command = body.get("command")
            workdir = k.work.get(work_id).get("workdir") or body.get("workdir")
        except Exception:
            title = None
    # The command and the workdir are the first two things a "why didn't my job run?" reader needs,
    # and the first version of this read did not carry them: `command` and `workdir` both came back
    # None on a schedule whose whole problem was a command that does not resolve. A read that omits
    # the thing the question is about answers a different question.
    row["title"], row["command"], row["workdir"], row["work"] = title, command, workdir, work_id
    row["plan"] = row.get("template_id")
    row["dispatches"] = [dict(r) for r in k.wconn.execute(
        "SELECT id, outcome, why, run_id, spawned_at, finished_at FROM dispatches "
        "WHERE schedule_id=? ORDER BY spawned_at DESC LIMIT ?", (args.schedule_id, args.dispatches))]
    # The failure streak is on the row already; the LAST OUTCOME is the one thing a reader wants
    # first, so it is named rather than left to be inferred from the list.
    row["last_outcome"] = row["dispatches"][0]["outcome"] if row["dispatches"] else None
    _out(args, row, "\n".join(
        [f"{row['id']}  {row['kind']} '{row['cron'] or row.get('event') or ''}' "
         f"{'on' if row['enabled'] else 'off'}",
         f"  title      {title or '(no plan)'}",
         f"  command    {command or '(wakes a body — no command)'}",
         f"  workdir    {workdir or '(the run directory)'}",
         f"  next fire  {row['next_run_at'] or 'NEVER — this row cannot fire'}",
         f"  last fire  {row['last_run_at'] or 'never'}",
         f"  streak     {row['failure_streak']}   missed {row['missed']}"]
        + [f"  {d['spawned_at'][:19]}  {d['outcome'] or 'open':<10} {d['why'] or ''}"
           for d in row["dispatches"]]))


@command("schedule enable", "chair", "enable a schedule (refuses an unstaffed lane unless --force; the refusal names the hire that works in that department's charter)",
         arg("schedule_id"), arg("--force", action="store_true",
                                   help="the Chair's explicit word: light it though its lane is unstaffed"))
def cmd_schedule_enable(args, k):
    _out(args, k.schedules.set_enabled(args.schedule_id, True, force=args.force),
         f"{args.schedule_id} enabled")


@command("schedule cron", "chair", "move a schedule's clock (5-field cron, UTC): recomputes the "
         "next fire from now. A schedule whose clock was wrong had no way to be corrected — the "
         "cron was fixed at insert, so the only fix was to disable and re-create the schedule, "
         "losing its history", arg("schedule_id"), arg("cron"))
def cmd_schedule_cron(args, k):
    # Prose on stdout, and its REFUSAL on stdout too — the one verb an agent cannot parse, and the
    # one whose whole job is to correct a clock. `holon: <error>` on stdout is read as data by any
    # caller that splits the stream.
    try:
        row = k.schedules.set_cron(args.schedule_id, args.cron)
    except ValueError as e:
        raise ValueError(str(e)) from None
    _out(args, row, f"{args.schedule_id} now runs {args.cron}")
    return 0


@command("schedule command", "chair", "repoint a schedule's command: the fix `schedule.dead` tells you to "
         "make, which no verb could make — the command lives in the approved plan's output body, so a "
         "script that moved left the clock firing at a path that no longer exists",
         arg("schedule_id"), arg("--command", required=True, help="the command this schedule runs from now on"),
         arg("--workdir", help="the directory the command runs in (default: the run directory)"))
def cmd_schedule_command(args, k):
    """Change what an approved operation runs, without re-approving it.

    `schedule.dead` says "fix the command or disable the row", and until this existed the CLI could
    only do the second: the command is written into the plan's OUTPUT body at approval, and nothing
    rewrote an output. Measured on the live instance: three enabled schedules still ran scripts under
    the retired `~/organism/organism` tree after those scripts had moved into `~/holon/departments/`
    — the work migrated and the clock did not.
    """
    from holon.core.db import log_event, write_txn
    from holon.execution.service import command_resolves
    s = k.schedules.get(args.schedule_id)
    if not s.get("template_id"):
        raise ValueError(f"schedule {args.schedule_id} has no plan, so it has no command to repoint "
                         "(it wakes a body)")
    plan_id = s["template_id"]
    out = k.work.output(plan_id)
    if out is None:
        raise ValueError(f"schedule {args.schedule_id}: its plan {plan_id} has no output to edit")
    body = dict(out["body"])
    old = body.get("command")
    if body.get("operation_steps"):
        # command and steps are mutually exclusive (the classifier prices them differently), so a
        # repoint onto a steps operation clears the steps rather than leaving both live
        body.pop("operation_steps", None)
    body["command"] = args.command
    # The workdir moves with the command: a script that moved takes its directory with it, and a
    # repoint that fixed the path but left the old workdir traded `schedule.dead` for
    # `schedule.workdir` — the same defect one field over. It lives on the WORK row, not in the
    # output body (`schedule.workdir` reads `w.workdir`), so the body edit alone would not move it.
    if args.workdir is not None:
        work_id = k.work.get(plan_id)["parent_id"]
        k.wconn.execute("UPDATE tasks SET workdir=? WHERE id=?", (args.workdir or None, work_id))
    with write_txn(k.wconn):
        k.wconn.execute("UPDATE outputs SET body=? WHERE id=?", (json.dumps(body), out["id"]))
        log_event(k.wconn, "schedule", args.schedule_id, None, None, k.actor,
                  f"command repointed: {old or '(none)'} -> {args.command}"
                  + (f"; workdir -> {args.workdir}" if args.workdir is not None else ""))
    if not command_resolves(args.command):
        print(f"holon: warning: `{args.command}` does not resolve on this machine yet — the next "
              f"firing will still be refused", file=sys.stderr)
    _out(args, k.schedules.get(args.schedule_id),
         f"{args.schedule_id} now runs `{args.command}`" + (f" (was `{old}`)" if old else ""))
    return 0


@command("schedule disable", "chair", "disable a schedule", arg("schedule_id"))
def cmd_schedule_disable(args, k):
    _out(args, k.schedules.set_enabled(args.schedule_id, False), f"{args.schedule_id} disabled")


# ── the automation lifecycle ──────────────────────────────────────────────
#
# An automation earns autonomy; it is not assumed it (R4). These commands are the whole surface:
# list what exists and what state it is in, move one, retire one. The flip to production is a Chair
# command because only the Chair may grant it -- and the check lives in `lifecycle.set_state`, not
# here, so a second caller cannot grant what this one refuses.

def _lifecycle(k):
    from holon.execution.lifecycle import Lifecycle
    if getattr(k, "lifecycle", None) is None:
        k.lifecycle = Lifecycle(k.wconn)
    return k.lifecycle


def _lifecycle_error():
    """The exception type, imported where it is caught rather than at module scope.

    `holon/cli.py` imports lazily throughout so a cold `--help` does not pull the kernel in; the
    lifecycle is one more, and the `except` below names it through this.
    """
    from holon.execution.lifecycle import LifecycleError
    return LifecycleError


def _find_lifecycle(lc, ref: str):
    for kind in vocab.AUTOMATION_KINDS:
        row = lc.row(kind, ref)
        if row is not None:
            return kind, row
    return None, None


@command("window", "any",
         "what happened while nobody was watching: silent failures and human interventions over "
         "a window, with the refusals that explain themselves",
         arg("--hours", type=float, default=24.0, help="the window to read (default 24)"),
         mutates=False)
def cmd_window(args, k):
    """The instrument the re-architecture's success condition is measured with.

    "Zero human interventions with zero silent failures, measured over an unattended window" is
    three measurements, and until this existed none of them had a surface: `status` counts points
    in time, `doctor` gates, and the refusal ledger was a column nobody read. A condition that
    cannot be read cannot be met.
    """
    from holon.execution import window as win
    reading = win.read(k, hours=args.hours)
    _out(args, reading, win.brief(reading))


@command("lifecycle list", "any",
         "every automation and its lifecycle state (proposed, testing, production, retired) and "
         "whether its quality dossier is proved -- a TESTING row with a proved dossier is one the "
         "Chair may flip")
def cmd_lifecycle_list(args, k):
    _k = k
    rows = _lifecycle(k).all()
    # PROVED IS THE COLUMN THAT DECIDES A FLIP, AND IT WAS INVISIBLE HERE. `state` alone reads
    # "testing" for all 125 automations, which is true and useless: the flip gate refuses a dossier
    # whose twice-run probe never ran, and until round 90 nothing produced one. With 35 automations
    # proved and 90 not, the surface the Chair would use to choose showed no difference at all --
    # the same shape as a gate whose producer nothing calls, one surface over.
    #
    # A TESTING row that is proved is exactly what "ready to flip" means, so the line says so. It
    # does not flip anything: the flip is `lifecycle set` and it stays the Chair's.
    def _line(r):
        proved = "proved" if r.get("probed") else "unproved"
        # TWO WAYS TO BE PROVED, AND THE ROW STORES ONLY THE BOOLEAN. A commanded
        # `--probe` runs a regression check twice; the heartbeat's sweep cannot command one (a
        # digest that sends, a posting that publishes) so it reads the automation's OWN successful
        # runs instead -- the same question answered by the real work. `probe_from_own_runs` says so
        # in its own verdict ("observed from the automation's own successful runs, not a commanded
        # double-run"), and the flip gate reads the boolean without knowing which produced it. The
        # line therefore reads the dossier's own `source` rather than guessing, because
        # `PROVED, may be flipped` on an own-runs proof and on a commanded one are different
        # strengths of evidence and the Chair is the one deciding.
        _src = ""
        if r.get("probed"):
            try:
                from holon.execution import dossier as _d
                from holon.execution.lifecycle import subject_key_for
                _pr = (_d.build(_k, subject_key_for(_k.wconn, r["kind"], r["ref"])).get("probe") or {})
                _src = " [commanded]" if _pr.get("source") == "command" else " [own runs]"
            except Exception:
                _src = ""
        mark = (f"  <- PROVED{_src}, may be flipped"
                if (r.get("probed") and r["state"] == "testing") else "")
        return (f"{r['state']:<11} {r['kind']:<10} {r['ref']}  {proved:<9} (since {r['since'][:19]}"
                + (f", by {r['changed_by']}" if r.get("changed_by") else "") + ")" + mark)
    _out(args, rows, "\n".join(_line(r) for r in rows) or "no automations are declared")


@command("lifecycle show", "any", "one automation's lifecycle row, including its dossier and its note",
         arg("ref"), mutates=False)
def cmd_lifecycle_show(args, k):
    lc = _lifecycle(k)
    kind, row = _find_lifecycle(lc, args.ref)
    if row is None:
        raise SystemExit(f"no automation {args.ref!r}")
    _out(args, dict(row),
         f"{row['state']:<11} {row['kind']:<10} {row['ref']}\n"
         f"since {row['since']} by {row['changed_by'] or 'unknown'}"
         + (f"\ndossier: {row['dossier']}" if row["dossier"] else "\ndossier: none")
         + (f"\nnote: {row['note']}" if row["note"] else ""))


@command("lifecycle promote", "chair",
         "flip an automation from testing to production: grant it full autonomy (Chair only)",
         arg("ref"), arg("--kind", choices=list(vocab.AUTOMATION_KINDS)),
         arg("--dossier", help="path to the quality dossier this grant rests on (required by R5)"))
def cmd_lifecycle_promote(args, k):
    if not args.kind:
        kind, _ = _find_lifecycle(_lifecycle(k), args.ref)
        if kind is None:
            raise SystemExit(f"no automation {args.ref!r}; pass --kind to declare one")
        args.kind = kind
    try:
        row = _lifecycle(k).set_state(args.kind, args.ref, "production", actor=vocab.CHAIR,
                                      note="promoted by the Chair", dossier=args.dossier)
    except _lifecycle_error() as e:
        # The rule's own message is the useful one -- it names the missing dossier and the command
        # that produces one. Letting it surface as a bare "authentication is not configured" would
        # send the operator to look at keys for a problem that is about evidence.
        raise SystemExit(str(e))
    _out(args, {"kind": args.kind, "ref": args.ref, "state": row},
         f"{args.ref} is now {row}: fully autonomous")


@command("lifecycle retire", "chair", "take an automation out of service, with a reason",
         arg("ref"), arg("--kind", choices=list(vocab.AUTOMATION_KINDS)), arg("--why"))
def cmd_lifecycle_retire(args, k):
    if not args.kind:
        kind, _ = _find_lifecycle(_lifecycle(k), args.ref)
        if kind is None:
            raise SystemExit(f"no automation {args.ref!r}")
        args.kind = kind
    row = _lifecycle(k).set_state(args.kind, args.ref, "retired", actor=vocab.CHAIR, note=args.why)
    _out(args, {"kind": args.kind, "ref": args.ref, "state": row}, f"{args.ref} is now {row}: {args.why}")


@command("lifecycle testing", "chair",
         "declare an automation, or move it back to testing (which withdraws autonomy)",
         arg("ref"), arg("--kind", choices=list(vocab.AUTOMATION_KINDS)))
def cmd_lifecycle_testing(args, k):
    if not args.kind:
        kind, _ = _find_lifecycle(_lifecycle(k), args.ref)
        if kind is None:
            raise SystemExit(f"no automation {args.ref!r}; pass --kind to declare one")
        args.kind = kind
    lc = _lifecycle(k)
    state = (lc.declare(args.kind, args.ref, actor=vocab.CHAIR)
             if lc.row(args.kind, args.ref) is None
             else lc.set_state(args.kind, args.ref, "testing", actor=vocab.CHAIR))
    _out(args, {"kind": args.kind, "ref": args.ref, "state": state}, f"{args.ref} is now {state}")


@command("lifecycle dedup",
         "any",
         "automations that are the same job twice: reports the redundant extras and, with --apply, "
         "retires them (Chair only). The ambiguous same-purpose case is reported and never auto-retired",
         arg("--apply", action="store_true",
             help="retire the redundant extras (Chair only); without it, only report"))
def cmd_lifecycle_dedup(args, k):
    plan = k.dedup_plan()
    if args.apply:
        out = k.dedup_apply(actor=vocab.CHAIR)
        _out(args, out,
             (f"retired {len(out['retired'])}: {', '.join(out['retired'])}" if out["retired"]
              else "nothing to retire")
             + (f"\nskipped: {out['skipped']}" if out.get("skipped") else "")
             + (f"\nambiguous (reported, not retired): "
                + "; ".join(f"{g['purpose']!r} -> {', '.join(g['refs'])}" for g in plan["ambiguous"])
                if plan["ambiguous"] else ""))
        return
    # the report: what it would do, and what it would not touch
    lines = []
    for p in plan["proposals"]:
        lines.append(f"retire {p['ref']}  (duplicate of {p['keep']}: {p['reason']}, "
                     f"clock {p['clock'] or 'none'})")
    for g in plan["ambiguous"]:
        lines.append(f"AMBIGUOUS same purpose {g['purpose']!r}: {', '.join(g['refs'])} "
                     "— two different jobs; rename one's purpose, or decide which to retire")
    _out(args, plan, "\n".join(lines) or "no duplicate automations")
@command("lifecycle adopt", "chair",
         "declare every automation the kernel runs that has no lifecycle row, and report the rows "
         "whose subject no longer exists. Dry-run unless --apply: declaring starts an automation at "
         "proposed, and a proposed automation does not fire",
         arg("--apply", action="store_true",
             help="actually declare (default reports only). Each declared automation lands at "
                  "proposed and will NOT fire until it is moved to testing"),
         arg("--then-testing", action="store_true",
             help="with --apply, move each newly declared automation straight to testing so nothing "
                  "stops firing, AND promote rows an earlier run left at proposed. This is the only "
                  "form that changes no behaviour"),
         arg("--prune-orphans", action="store_true",
             help="with --apply, retire lifecycle rows whose ref no longer resolves (destructive: "
                  "the row's note and dossier pointer go with it)"))
def cmd_lifecycle_adopt(args, k):
    """R1/R4: the lifecycle governs what the kernel RUNS, and nothing counted.

    THE IDENTITY SPACES, BECAUSE GETTING THIS WRONG DELETES DATA. An `operation` lifecycle row is
    keyed by its SCHEDULE id -- `lifecycle.subject_key_for` translates that to `template:<id>`
    through the schedules row. An earlier version joined operations on `tasks.id`, classified all
    62 valid schedule-keyed rows as orphans, and would have deleted them. The round-55 review
    caught it. Anything that writes here must read `subject_key_for` first.

    Dry-run by default, because the naive form STOPS every declared automation: `declare()` starts
    at `proposed`, and a proposed automation does not fire. `--then-testing` also promotes rows an
    earlier interrupted run stranded there, because the run meant to RESUME a migration must not be
    the one that skips it (round 56).
    """
    lc = _lifecycle(k)
    pending: list[tuple[str, str]] = []
    for r in k.wconn.execute(
            "SELECT s.id FROM schedules s WHERE s.template_id IS NOT NULL AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='operation' AND l.ref=s.id) ORDER BY s.id"):
        pending.append(("operation", r[0]))
    for r in k.wconn.execute(
            "SELECT a.id FROM adopted_automations a WHERE NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='adopted' AND l.ref=a.id) ORDER BY a.id"):
        pending.append(("adopted", r[0]))
    for r in k.wconn.execute(
            "SELECT s.id FROM schedules s WHERE s.kind='wake' AND NOT EXISTS ("
            "  SELECT 1 FROM automation_lifecycle l "
            "  WHERE l.kind='wake' AND l.ref=s.id) ORDER BY s.id"):
        pending.append(("wake", r[0]))
    orphans: list[tuple[str, str]] = []
    for r in k.wconn.execute(
            "SELECT l.kind, l.ref FROM automation_lifecycle l WHERE l.kind='operation' "
            "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)"):
        orphans.append(("operation", r[1]))
    for r in k.wconn.execute(
            "SELECT l.kind, l.ref FROM automation_lifecycle l WHERE l.kind='wake' "
            "AND NOT EXISTS (SELECT 1 FROM schedules s WHERE s.id=l.ref)"):
        orphans.append(("wake", r[1]))
    for r in k.wconn.execute(
            "SELECT l.kind, l.ref FROM automation_lifecycle l WHERE l.kind='adopted' "
            "AND NOT EXISTS (SELECT 1 FROM adopted_automations a WHERE a.id=l.ref)"):
        orphans.append(("adopted", r[1]))
    # A ROW ALREADY AT `proposed` IS NOT PENDING -- AND THAT STRANDED THEM. `--apply` puts every
    # new row at proposed (declared, but not firing), so a second `--apply --then-testing` found
    # NOT EXISTS false, declared nothing, and left the fleet stopped.
    resuming = []
    if args.then_testing:
        for r in k.wconn.execute(
                "SELECT kind, ref FROM automation_lifecycle WHERE state='proposed'"):
            resuming.append((r[0], r[1]))
    if not args.apply:
        _out(args, {"pending": [{"kind": kd, "ref": rf} for kd, rf in pending],
                    "orphans": [{"kind": kd, "ref": rf} for kd, rf in orphans],
                    "would_stop": len(pending) if not args.then_testing else 0},
             "\n".join(
                 [f"{len(pending)} automation(s) have no lifecycle row:"]
                 + [f"  {kd} {rf}" for kd, rf in pending]
                 + ([""] if pending else [])
                 + [f"{len(orphans)} lifecycle row(s) name a subject that no longer exists:"]
                 + [f"  {kd} {rf}" for kd, rf in orphans]
                 + ["", "Nothing was changed. --apply declares them; add --then-testing so they do "
                      "not stop firing; --prune-orphans removes the rows above (destructive)."]))
        return
    declared = []
    for kd, rf in pending:
        try:
            state = lc.declare(kd, rf, actor=vocab.CHAIR,
                               note="adopted by lifecycle adopt (round 51 coverage repair)")
            if args.then_testing and state == "proposed":
                state = lc.set_state(kd, rf, "testing", actor=vocab.CHAIR)
            declared.append({"kind": kd, "ref": rf, "state": state})
        except Exception as e:
            declared.append({"kind": kd, "ref": rf, "error": str(e)})
    pruned = 0
    if args.prune_orphans:
        for kd, rf in orphans:
            # Retire rather than delete: the row is audit history, and law 7 wants an actor and a
            # reason on anything that changes governance. A DELETE erases all three.
            try:
                lc.set_state(kd, rf, "retired", actor=vocab.CHAIR,
                             note="pruned by lifecycle adopt: no such subject")
                pruned += 1
            except Exception:
                # A fallback for a row that cannot be retired (an unknown kind, an empty ref).
                cur = k.wconn.execute(
                    "DELETE FROM automation_lifecycle WHERE kind=? AND ref=?", (kd, rf))
                pruned += max(cur.rowcount, 0)
    # ONE PARTITION, so the summary and the error list cannot disagree. Two expressions over the
    # same list is how a summary says "declared 58" while 58 declarations failed.
    bad = [d for d in declared if "error" in d]
    ok = [d for d in declared if "error" not in d]
    promoted = []
    for kd, rf in resuming:
        try:
            promoted.append({"kind": kd, "ref": rf,
                             "state": lc.set_state(kd, rf, "testing", actor=vocab.CHAIR)})
        except Exception as e:
            promoted.append({"kind": kd, "ref": rf, "error": str(e)})
    failed = bad + [d for d in promoted if "error" in d]
    _out(args, {"declared": declared, "promoted": promoted, "pruned": pruned,
                "errors": failed},
         f"declared {len(ok)} of {len(declared)}"
         + (f" ({sum(1 for d in ok if d.get('state') == 'testing')} at testing)" if ok else "")
         + (f", promoted {sum(1 for d in promoted if 'error' not in d)} of {len(promoted)} "
            f"already-proposed row(s)" if resuming else "")
         + f", pruned {pruned} orphan(s)"
         + (f" -- {len(failed)} FAILED"
            + (": " + "; ".join(d.get("error", "") for d in failed[:3]) if failed else "")
            if failed else "")
         + ("" if args.then_testing else
            " -- they are at PROPOSED and will not fire until moved to testing"))


@command("lifecycle dossier", "any",
         "one automation's quality dossier: what it actually wrote (measured), its runs by failure "
         "class, and how long it ran the last --run",
         arg("ref"), arg("--probe", help="a command to run twice, to see whether the output moves"),
         arg("--runs", type=int, default=2, help="probe repetitions (default 2)"))
def cmd_lifecycle_dossier(args, k):
    """Accept the id the operator HOLDS -- a schedule id, a work id, or a `template:`/`work:` key.

    The lifecycle keys an operation by its schedule id and the dossier keys it by its template id.
    Before this resolved the two, `holon lifecycle dossier sch_…` fell through to a query on an
    empty parent id and printed a dossier reporting zero runs for a live operation, which reads as
    "this automation has never done anything".
    """
    from holon.execution import dossier
    from holon.execution.lifecycle import subject_key_for
    lc = _lifecycle(k)
    kind, row = _find_lifecycle(lc, args.ref)
    if row is not None:
        subject = subject_key_for(k.wconn, kind, args.ref)
        d = dossier.build(k, subject, probe_command=args.probe)
        # A dossier is only PROVED if the probe actually ran, and twice is what "twice-run" means:
        # one run shows the command works, two show it works the same way twice. migration 0039
        # stores that, and the flip gate reads it.
        probed = False
        if args.probe:
            times = args.runs if getattr(args, "runs", None) and args.runs >= 2 else 2
            d["probe"] = dossier.regression_probe(k, args.probe, times=times)
        # READ THE VERDICT, do not recompute it. The sweep has to reach the same answer from the
        # same dossier, and two copies of "what counts as proved" is the shape that drifts.
        _pr = d.get("probe") or {}
        _runs = _pr.get("runs")
        _n = _runs if isinstance(_runs, int) else len(_runs or [])
        # AND NOT REGRESSED. `probe_from_own_runs` filters its query to `status='succeeded'` before
        # the LIMIT, so two successes from January plus a failure an hour ago read `ran: True` and
        # two runs -- which would set `probed=1` on an automation that is currently failing, and the
        # flip gate reads only the boolean. The probe now reports `regressed`; a reader that ignores
        # it is the same defect one layer up.
        probed = bool(_pr.get("ran")) and _n >= 2 and not _pr.get("regressed")
        lc.set_dossier(kind, args.ref, f"dossier:{args.ref}", probed=probed)
        d["automation"]["ref"] = args.ref
        _out(args, d)
        return
    # Not a lifecycle row: accept a raw subject key, so a dossier is reachable for an automation
    # nobody has declared yet.
    if ":" in args.ref:
        d = dossier.build(k, args.ref, probe_command=args.probe)
        if args.probe:
            times = args.runs if getattr(args, "runs", None) and args.runs >= 2 else 2
            d["probe"] = dossier.regression_probe(k, args.probe, times=times)
        _out(args, d)
        return
    raise SystemExit(f"no automation {args.ref!r}")


@command("lifecycle gates", "any",
         "every automation the breaker is holding back, with the mode and the reason "
         "-- a refusal nothing explains is the failure this surface exists to prevent",
         mutates=False)
def cmd_lifecycle_gates(args, k):
    from holon.execution.breaker import Breaker
    b = getattr(k.work, "breaker", None) or Breaker(k.wconn)
    rows = b.gated_subjects()
    _out(args, rows, "\n".join(
        f"{r['mode']:<12} {r['subject_key']:<28} {r['stage']:<10} {r['state']:<9} "
        f"streak={r['streak']:<3} since {str(r['gated_at'])[:19]}"
        + (f"\n{'':<12} reason: {r['note']}" if r.get("note") else "")
        + (f"\n{'':<12} NOTE: probing -- one run is allowed through; it re-locks if it fails"
           if r["state"] == "probing" else "")
        + (f"\n{'':<12} re-arms when: {r['check_id']} passes" if r.get("check_id") else
           f"\n{'':<12} re-arms when: the Chair releases it (`holon lifecycle release "
           f"--stage {r['stage']} {r['subject_key']}`)")
        for r in rows) or "nothing is gated")


@command("lifecycle release", "chair",
         "release a gated automation to ONE probe run: it runs once, and a failure re-locks it",
         arg("ref"), arg("--stage", default="execute", help="the stage the gate is on"))
def cmd_lifecycle_release(args, k):
    from holon.execution.breaker import Breaker
    b = getattr(k.work, "breaker", None) or Breaker(k.wconn)
    ok = b.release(args.ref, args.stage, by=vocab.CHAIR)
    if not ok:
        raise SystemExit(f"{args.ref} is not gated at {args.stage}; nothing to release")
    _out(args, {"ref": args.ref, "stage": args.stage, "state": "probing"},
         f"{args.ref} released to one probe run at {args.stage}")


# ── communication ─────────────────────────────────────────────────────────
def _sender(args, k) -> str:
    me = _me(args, k, required=False)
    return f"emp:{me}" if me else vocab.CHAIR


@command("msg send", "employee", "message a colleague, a department, the organization or the Chair",
         AS, arg("to", help="emp:<id> | dept:<slug> | org | chair"), arg("body", text=True), arg("--task"),
         arg("--kind", choices=list(vocab.MESSAGE_KINDS),
             help="the message kind; the default is `dm`, or `channel` to a department or the org. "
                  "Send `question` or `request` to the Chair and the digest owes it until it is answered "
                  "or delivered"),
         arg("--literal", action="store_true", help="the body is literal text: a runtime relaying it must not "
             "let '@path' or '-' choose a file"))
def cmd_msg_send(args, k):
    body = args.body if args.literal else _text_arg(args.body)
    kind = args.kind or ("channel" if args.to.startswith(("dept:", "org")) else "dm")
    mid = k.work.post_message(_sender(args, k), args.to, body, kind=kind, task_id=args.task)
    _out(args, {"id": mid}, f"sent {mid} to {args.to}")


@command("msg inbox", "employee", "your messages (and your department's)", AS, mutates=False)
def cmd_msg_inbox(args, k):
    ms = k.inbox(_sender(args, k))
    _out(args, ms, "\n".join(f"{m['ts'][:16]} [{m['kind']}] {m['sender']} → {m['to_ref']}: {m['body'][:160]}"
                             for m in ms) or "inbox empty")


@command("msg reply", "employee", "answer a message, in the thread it belongs to",
         AS, arg("message", help="the message id you are answering"), arg("body", text=True),
         arg("--literal", action="store_true", help="the body is literal text: a runtime relaying it must not "
             "let '@path' or '-' choose a file"))
def cmd_msg_reply(args, k):
    body = args.body if args.literal else _text_arg(args.body)
    mid = k.work.reply(args.message, _sender(args, k), body)
    _out(args, {"id": mid}, f"replied {mid} in the thread it answers")


@command("topic bind", "chair",
         "bind a forum topic to an employee: the kernel mints the mapping (AD-007)",
         arg("chat_id", type=int, help="the supergroup's chat id"),
         arg("topic_id", type=int, help="the topic's message_thread_id"),
         arg("employee", help="the employee the topic belongs to"),
         arg("--title", default="", help="a label for the topic"))
def cmd_topic_bind(args, k):
    # AD-007's minting path. The kernel resolves the employee and writes the mapping, so the
    # adapter never authors an identity -- it stores what it is handed. Chair-only: a topic binds
    # a conversation to an agent's authority, and an employee who could bind their own topic would
    # be choosing which identity answers them.
    r = k.org.bind_topic(args.chat_id, args.topic_id, args.employee, title=args.title)
    _out(args, r, "\n".join([
        f"topic {r['topic_id']} in chat {r['chat_id']} -> {r['employee_id']}",
        f"minted by {r['minted_by']}" + (f" · {r['title']}" if r['title'] else ""),
        "",
        "The adapter reads this with `topic list`; it never derives it from the platform."]))


@command("topic unbind", "chair",
         "remove a topic binding; the topic stops resolving to that employee",
         arg("chat_id", type=int, help="the supergroup's chat id"),
         arg("topic_id", type=int, help="the topic's message_thread_id"))
def cmd_topic_unbind(args, k):
    removed = k.org.unbind_topic(args.chat_id, args.topic_id)
    _out(args, {"removed": removed},
         f"topic {args.topic_id} unbound" if removed
         else f"topic {args.topic_id} in chat {args.chat_id} was not bound")


@command("topic list", "any",
         "every topic bound to an employee, newest first (what the adapter reads)",
         mutates=False)
def cmd_topic_list(args, k):
    rows = k.org.topic_bindings()
    _out(args, rows, "\n".join(
        f"{r['chat_id']}:{r['topic_id']:<12} {r['employee_id']:<28} "
        f"{r.get('employee_name') or '(gone)'}  {r.get('title') or ''}  [{r['minted_by']}]"
        for r in rows) or "no topics are bound; `holon topic bind <chat> <topic> <emp>`")


@command("msg ack", "employee",
         "acknowledge a message: `acked_at` is stamped and the heartbeat stops re-offering it",
         AS, arg("message", help="the message id you are acknowledging"))
def cmd_msg_ack(args, k):
    # T-20. The flag existed, `Work.ack` existed, and nothing set it: `acked_at` was reachable
    # only from Python, while the heartbeat re-offers an unacked message on every tick and the
    # messages screen shows the requirement to a reader who could not clear it. Idempotent --
    # `Work.ack` filters on `acked_at IS NULL`, so a second call is a no-op rather than a new
    # stamp, and the reply says which happened.
    before = {m["id"]: m for m in k.work.messages(limit=500)}
    k.work.ack([args.message])
    after = {m["id"]: m for m in k.work.messages(limit=500)}
    was = (before.get(args.message) or {}).get("acked_at")
    now = (after.get(args.message) or {}).get("acked_at")
    # The note is IN THE PAYLOAD, not only in the prose: `--json` is the surface a caller and a
    # runtime read, and a note that exists only on the human path is a fact half the readers
    # cannot see. "already" matters -- it is the difference between an ack and a no-op.
    note = ("was already acknowledged" if was else
            "acknowledged" if now else
            "no such message, so nothing was acknowledged")
    _out(args, {"id": args.message, "acked": bool(now), "note": note}, note)


@command("msg thread", "employee", "read a conversation: the message and every reply to it",
         AS, arg("message", help="any message id in the thread"), mutates=False)
def cmd_msg_thread(args, k):
    ms = k.work.thread(args.message)
    _out(args, ms, "\n".join(f"{m['ts'][:16]} [{m['kind']}] {m['sender']} → {m['to_ref']}: {m['body'][:200]}"
                             for m in ms) or "no such thread")


@command("msg request", "employee", "ask another department for work (it becomes work there)",
         AS, arg("dept"), arg("title"), arg("--intent", required=True, text=True, help="text, '-' for stdin, or @file"),
         arg("--acceptance", text=True, help="text, '-' for stdin, or @file"),
         arg("--service", metavar="unit:service", help="a declared service (K-5): validated against the "
             "bylaws registry, and named in the request so the performer knows which entry point to run"),
         arg("--priority", type=int, default=3, choices=list(vocab.PRIORITIES)))
def cmd_msg_request(args, k):
    title = args.title
    if args.service:
        u, _, s = args.service.rpartition(":")
        if not u or not k.wconn.execute("SELECT 1 FROM unit_services WHERE slug=? AND service=?",
                                       (u, s)).fetchone():
            raise ValueError(f"{args.service!r} is not a declared service (holon bylaws sync; "
                             "api_services lists them)")
        title = f"[{args.service}] {title}"
    t = k.request(_sender(args, k), args.dept, title, _text_arg(args.intent),
                  acceptance=_text_arg(args.acceptance), priority=args.priority)
    _out(args, t, f"request filed as {t['id']} in {args.dept}")


# ── knowledge ─────────────────────────────────────────────────────────────
@command("migrate", "chair", "apply pending schema migrations explicitly, snapshotting first",
         arg("--to", metavar="DB", choices=["work", "memory", "both"], default="both",
             help="which database to migrate (default: both)"),
         arg("--yes", action="store_true",
             help="apply without the pre-migration snapshot prompt (NOT recommended: the snapshot "
                  "is the only way back if a migration is wrong)"))
def cmd_migrate(args, k):
    """R7: a schema change is a deliberate act, not a side effect of opening a database.

    `Kernel.__init__` used to call `db.migrate` on every construction, so any writable process
    that opened an instance upgraded it. MEASURED 2026-11-18: migration 0032 rode in before its
    `vocab.py` update, and every kernel call broke for hours -- `RuntimeError: this instance was
    migrated by a newer Holon`. Nothing had asked for the migration; opening the database was
    the request.

    The pre-migration snapshot is not optional ceremony. A migration is a one-way door on the
    data, and until the snapshot exists there is no door back at all.
    """
    from holon.core import db
    from holon.integrity import backup as backup_mod
    home = k.home
    targets = {"work": [(k.wconn, "work", home.work_db)],
               "memory": [(k.mconn, "memory", home.memory_db)]}
    todo = []
    for key, entries in targets.items():
        if args.to not in ("both", key):
            continue
        for conn, name, path in entries:
            pending = db.pending(conn, name)
            if pending:
                todo.append((conn, name, path, pending))
    if not todo:
        print("nothing to migrate: every shipped migration is applied")
        return
    for conn, name, path, pending in todo:
        print(f"{name}: {len(pending)} pending -- {', '.join(pending)}")
    snap = None
    if not args.yes:
        dest = home.root / "backups"
        snap = backup_mod.backup(k, str(dest))
        print(f"snapshot: {snap.get('dest') or snap}")
    else:
        print("WARNING: --yes skips the snapshot; a wrong migration is then unrecoverable")
    for conn, name, path, pending in todo:
        applied = db.migrate(conn, name)
        print(f"{name}: applied {', '.join(applied) if applied else '(nothing)'}")
    if snap:
        print(f"rollback if needed: holon restore {snap.get('dest') or ''}")


@command("memory add", "employee", "add to institutional memory",
         AS, arg("--scope", required=True, help="emp:<id> | dept:<slug> | org | <project ref> | class:<name>"),
         arg("--kind", required=True, choices=list(vocab.MEMORY_KINDS)), arg("--content", required=True, text=True),
         arg("--provenance"), arg("--confidence", default="medium", choices=list(vocab.CONFIDENCE)),
         arg("--pin", action="store_true"),
         arg("--literal", action="store_true", help="the content is literal text: a runtime relaying it must not "
             "let '@path' or '-' choose a file"))
def cmd_memory_add(args, k):
    p = args.principal
    if p.kind == "employee":
        me = k.org.employee(p.employee_id)
        if args.scope.startswith("emp:") and args.scope != f"emp:{me['id']}":
            raise PermissionError("employees write only their own emp: scope")
        if args.scope.startswith("dept:") and args.scope != f"dept:{me['dept']}":
            raise PermissionError("employees write only their own department's scope")
        if args.scope == "org" or args.pin:
            raise PermissionError("org-scope and pinned memory are the Chair's (promotion does the rest)")
        # R-0, the shared-scope fence: cross-cutting scopes reach work the writer does not own, and
        # steering kinds there read as binding law for every covering run — so an employee may
        # contribute non-steering knowledge only to a class their department performs, and steering
        # kinds (constraint/decision/preference) reach shared scopes only through consolidation,
        # a plan review, or the Chair. (emp:/dept:/org were decided above.)
        shared = args.scope.startswith("class:") or (":" in args.scope and not args.scope.startswith(("emp:", "dept:")))
        if shared and args.kind in vocab.STEERING_KINDS:
            raise PermissionError("steering kinds reach shared scopes only through consolidation or the Chair")
        if shared and args.scope.startswith("class:"):
            classes = {r[0] for r in k.wconn.execute(
                "SELECT DISTINCT task_class FROM tasks WHERE dept_id=(SELECT id FROM departments WHERE slug=?)"
                " AND task_class IS NOT NULL", (me["dept"],))}
            if args.scope[len("class:"):] not in classes:
                raise PermissionError("employees contribute to a class scope only for classes their department performs")
        if shared and not args.scope.startswith("class:"):
            # a project ref: only the scope of work in the writer's own department
            own = k.wconn.execute("SELECT 1 FROM tasks WHERE project_ref=? AND dept_id=(SELECT id FROM departments"
                                  " WHERE slug=?)", (args.scope, me["dept"])).fetchone()
            if not own:
                raise PermissionError("employees write project scopes only for work their department owns")
    it = k.memory.add_item(args.scope, args.kind, args.content if args.literal else _text_arg(args.content),
                           args.provenance or p.actor, confidence=args.confidence, pinned=args.pin)
    _out(args, it, f"{it['id']} {it['action']}")


def _department_classes(k, dept_slug: str) -> set[str]:
    """The task classes a department performs. One query, two callers -- it was inline in the write
    fence and would otherwise have been restated here for the read fence."""
    return {r[0] for r in k.wconn.execute(
        "SELECT DISTINCT task_class FROM tasks WHERE dept_id=(SELECT id FROM departments WHERE slug=?)"
        " AND task_class IS NOT NULL", (dept_slug,))}


def _read_scopes(k, args) -> list[str] | None:
    """The scopes this caller may READ, or None for an unfenced principal (the Chair).

    The write side has been fenced since R-0; the read side was not, so `memory search` with no
    `--scope` returned another department's `constraint` rows -- its binding law -- to anyone who
    asked. An employee reads its own `emp:`, its department's `dept:`, the whole org's `org`, and
    the `class:` scopes its department performs.
    """
    p = args.principal
    if p.kind != "employee":
        return None
    me = k.org.employee(p.employee_id)
    return ([f"emp:{me['id']}", f"dept:{me['dept']}", "org"]
            + [f"class:{c}" for c in sorted(_department_classes(k, me["dept"]))])


def _fenced(items: list[dict], scopes: list[str] | None) -> list[dict]:
    """The read rule, and it is the BUNDLE's rule imported rather than restated (M-6).

    Readable = your scopes, OR a transferable kind. Steering kinds (constraint/decision/preference)
    are one department's binding law and stay behind the fence; a `fact` is context and crosses.
    """
    if scopes is None:
        return items
    from holon.capabilities.context import TRANSFERABLE_KINDS

    return [i for i in items if i["scope"] in scopes or i["kind"] in TRANSFERABLE_KINDS]


@command("memory search", "any", "search institutional memory", arg("query"), arg("--scope"),
         arg("--limit", type=int, default=10), mutates=False)
def cmd_memory_search(args, k):
    scopes = _read_scopes(k, args)
    if args.scope and scopes is not None and args.scope not in scopes:
        raise PermissionError(
            f"scope {args.scope!r} is not one you may read; yours are {', '.join(scopes)}")
    items = _fenced(
        k.memory.search(args.query, scopes=[args.scope] if args.scope else None, limit=args.limit),
        scopes)
    _out(args, items, "\n".join(
        f"{i['id']}  [{i['scope']}/{i['kind']}] {i['content']} (confidence: {i['confidence']}"
        + (f"; provenance: {i['provenance']}" if i.get("provenance") else "") + ")"
        for i in items) or "no matches")


@command("memory episodes", "any", "search past run digests for problems like this", arg("query"),
          arg("--scope"), arg("--limit", type=int, default=10), mutates=False)
def cmd_memory_episodes(args, k):
    scopes = _read_scopes(k, args)
    if args.scope and scopes is not None and args.scope not in scopes:
        raise PermissionError(
            f"scope {args.scope!r} is not one you may read; yours are {', '.join(scopes)}")
    eps = k.memory.search_episodes(args.query, scopes=[args.scope] if args.scope else None, limit=args.limit)
    if scopes is not None:
        eps = [e for e in eps if e["scope"] in scopes]
    _out(args, eps, "\n".join(
        f"{e['ts'][:16]}  [{e['scope']}] {e['outcome'] or e['scope']} — {e['digest']}"
        + (f" (task:{e['task_id']})" if e.get("task_id") else "") for e in eps) or "no matches")


@command("census", "any", "the tree and the instance read as CLASSES, with what each holds",
         arg("--scope", choices=["repo", "instance"], default="repo",
             help="repo = the Record Manifest's classes against disk; instance = the instance root"),
         arg("--check", action="store_true",
             help="exit non-zero when a declared class has nothing on disk, or a stray db sits at the instance root"),
         arg("--prune", action="store_true",
             help="with --scope instance: drop the older holon.toml backups, newest-N (the live config is never touched)"))
def cmd_census(args, k):
    # G1 and G8. 141 docs, 96 tools/ files and 112 design records, none inventoried; and an 8 KB
    # stray work.db at the instance root beside fifteen config backups, invisible to every gate.
    # The Manifest is the declaration, this is the fact, and the distance between them is the finding.
    from holon.integrity import census

    rows = census.instance(k) if args.scope == "instance" else census.repo(k)
    _out(args, rows, "\n".join(
        (f"{r['class']}: {r['found']}" + (f" ({r['bytes']} bytes)" if r.get("bytes") else "")
         + ("" if r.get("declared", True) else "  [undeclared]")
         + (f"  <- {r['detail'][:3]}" if r.get("detail") else "")) for r in rows)
        or "nothing is there")
    if args.prune:
        removed = census.prune(k)
        _out(args, {"pruned": removed}, "\n".join(
            f"removed {r['path']} ({r['bytes']} bytes)" for r in removed)
            or "nothing to prune")
    if args.check:
        problems = census.check(k, args.scope)
        if problems:
            raise SystemExit("census: " + "; ".join(problems))


@command("manifest list", "any", "the record manifest: one row per artifact class, and what each is owed",
         arg("--owed", action="store_true", help="only classes whose expiry condition is still owed"))
def cmd_manifest_list(args, k):
    # Item #3 of docs/design/2026-11-18-the-two-drives-in-tandem.md. The object exists to be READ by
    # both drives: Agape needs to know what it is watching, Eros needs to know what it has already
    # added before adding more. Until this command the module's only caller was a test.
    from holon.execution import manifest

    rows = manifest.owed(k) if args.owed else manifest.rows(k)
    # The census first (audit finding 6): `manifest.census()` was a derived summary with no caller,
    # and it is the one number a reader wants before the rows -- how many classes, in which state.
    c = manifest.census(k)
    tally = "  ".join(f"{state}={n}" for state, n in c.items() if state != "classes")
    body = [f"{r['class']}  carrier={r['carrier']}  consumer={r['consumer']}"
            f"  fitness={r['fitness'] or 'UNDECLARED'}  expiry={r['expiry'] or '-'}"
            f"  census={r.get('census_state') or '-'}" for r in rows]
    if not body and args.owed:
        body = ["every declared class has an expiry condition"]
    _out(args, rows, "\n".join([f"census: {c['classes']} class(es)  {tally}"] + body))


@command("manifest declare", "chair",
         "declare an artifact class (Branch E's move): the birth creates Agape's surveillance for it",
         arg("class_name"), arg("--carrier", required=True), arg("--owner", required=True),
         arg("--consumer", required=True), arg("--surface", required=True),
         arg("--fitness", default=None,
             help="the evidence a retention claim rests on, or 'none' for no evidence yet"))
def cmd_manifest_declare(args, k):
    # The actor is the Chair and not an employee on purpose: declaring a class adds permanent surface
    # that Agape must watch for as long as it exists. That is an architecture act, which is the one
    # thing the standing ruling reserves for the Chair -- the system operates its own routines, and
    # this is not a routine.
    from holon.core import vocab
    from holon.execution import manifest

    fitness = args.fitness if args.fitness else None
    if fitness and fitness != vocab.MANIFEST_FITNESS_NONE:
        pass
    row = manifest.declare(k, args.class_name, carrier=args.carrier, owner=args.owner,
                           consumer=args.consumer, surface=args.surface, fitness=fitness)
    _out(args, {"manifest": row},
         f"{row['class']} declared; Agape is already watching it "
         f"(census={row.get('census_state') or 'expiry_owed'})")


@command("manifest set-expiry", "chair",
         "Branch I's move: the condition under which this class is retired (blank to withdraw it "
         "and return the class to Branch I's queue)",
         arg("class_name"), arg("--condition", default=None,
                                help="the condition; pass '' to withdraw it and return the class to Branch I's queue"))
def cmd_manifest_set_expiry(args, k):
    # B8/drives-round: Branch I's writer existed with zero callers. `set_expiry` and
    # `set_supersedes` were complete, refused the other branch's fields correctly, and no command
    # reached either -- so `manifest review` printed the classes owed an expiry and nothing could
    # satisfy them. A reader with no writer is the defect class this audit keeps finding.
    #
    # The actor is the Chair, as with `declare`: deciding when an artifact class retires is an
    # architecture act, not a routine the system runs on itself.
    from holon.execution import manifest

    row = manifest.set_expiry(k, args.class_name, expiry=args.condition)
    said = row.get("expiry") or "withdrawn; back in Branch I's queue"
    _out(args, {"manifest": row}, f"{row['class']}: expiry {said}")


@command("manifest set-supersedes", "chair",
         "Branch I's other move: the class this one replaces (blank to withdraw the supersession)",
         arg("class_name"), arg("--replaces", default=None,
                                help="the class this one supersedes, or '' to withdraw"))
def cmd_manifest_set_supersedes(args, k):
    from holon.execution import manifest

    row = manifest.set_supersedes(k, args.class_name, supersedes=args.replaces)
    _out(args, {"manifest": row},
         f"{row['class']}: supersedes {row.get('supersedes') or '(nothing)'}")


@command("manifest review", "chair", "what the manifest is still owed: classes with no expiry condition",
         arg("--limit", type=int, default=50, help="rows to show"))
def cmd_manifest_review(args, k):
    # The reader for `manifest_surveillance.census_state = 'expiry_owed'`. A writer with no reader is
    # the defect this audit keeps finding, so the census state gets a door in the same batch as the
    # class that writes it.
    from holon.execution import manifest

    owed = manifest.owed(k)[:args.limit]
    _out(args, owed, "\n".join(
        f"{r['class']}: no expiry condition set (carrier={r['carrier']})" for r in owed)
        or "every declared class has an expiry condition")


@command("variation reading", "any",
         "what the ledger holds and what the intake could not read (the sensor's own failure modes)",
         arg("--limit", type=int, default=200, help="rows to show in each list"))
def cmd_variation_reading(args, k):
    """THE READ SURFACE FOR A READER THAT HAD NONE.

    `variation.readers.reading(k)` returns the ledger's counts AND the `unmeasured` list -- "each
    entry names a source and why it has no number, so a reader can tell an empty ledger from a blind
    sensor". Its only callers were tests: the census across `holon/`, `tests/` and `adapters/`
    returned the module and the suite, and no surface. It was also the last remaining production path
    that pays `collect()`'s capability-root walk -- measured 0.861 s against `brief()`'s 0.004 s.

    THE ROW IS WIRING RATHER THAN DELETING, BECAUSE ROUND 310 MEASURED WHY. The exploration-debt
    reading was wrong in BOTH directions for eight days and nothing said so: 390 rows no source
    stated any more, 655 stated today that were never recorded, and two of six sources that had
    never once produced a row. The one reader that could have named the blind sources was the one
    with no surface. Deleting it would have removed the only place the sensor's blindness could be
    SEEN -- the estate could not ask whether its debt number was measured or guessed.

    `unmeasured` comes LAST in the text output deliberately: it is the line that says whether the
    numbers above it are evidence.
    """
    from holon.execution import variation
    got = variation.reading(k)
    text = "\n".join(
        [f"stated shortfalls   {got['shortfalls']} ({got['unexperimented']} with no experiment)",
         f"variations          {got['variations']}"
         f"  (assayed {got['assayed']}, retained {got['retained']}, "
         f"grafted {got['grafted']}, reverted {got['reverted']})",
         f"sources read        {got['sources_read']}"])
    blind = got["unmeasured"]
    text += "\n" + (f"UNMEASURED          {len(blind)}"
                    f"{' (the numbers above are NOT evidence for these)' if blind else ''}")
    for u in blind[:args.limit]:
        text += f"\n  - {u['source']}: {u.get('reason') or u.get('state') or 'no reason given'}"
    _out(args, got, text)


@command("variation list", "any", "Branch E's ledger: stated shortfalls, and what was tried against them",
         arg("--shortfall", metavar="KEY", help="one shortfall's variations"),
         arg("--state", choices=list(vocab.DIFFERENTIA_STATES), help="only variations in this state"),
         arg("--limit", type=int, default=50, help="rows to show"))
def cmd_variation_list(args, k):
    # Item #5 of docs/design/2026-11-18-the-two-drives-in-tandem.md. The intake loop writes this
    # ledger on every heartbeat; until this command nothing could read it, which is the defect this
    # audit keeps finding one layer up -- a writer with no reader is a fixture.
    from holon.execution import variation

    rows = [r for r in variation.ledger(k, args.shortfall) if not args.state or r["state"] == args.state]
    lines = []
    for r in rows[:args.limit]:
        lines.append(f"{r['id']}. [{r['state']}] {r['dimension']} -> {r['surface']}"
                     f"  cost={'unpriced' if r['cost'] is None else r['cost']}"
                     f"  successes={r['successes']}")
        for a in r["assays"][-1:]:
            lines.append(f"   {a['metric']} {a['before_value']} -> {a['after_value']} "
                         f"(n={a['before_n']}/{a['after_n']})"
                         + ("" if a["complete"] else f"  INCOMPLETE: {a['reason']}"))
    _out(args, rows[:args.limit], "\n".join(lines) or "nothing has been tried yet")


@command("variation assay", "any", "measure fitness before and after one variation (the Assay)",
         arg("id", type=int, metavar="VARIATION_ID"),
         arg("--metric", choices=list(vocab.ASSAY_METRICS), default=vocab.ASSAY_DEFAULT_METRIC),
         arg("--days", type=int, default=None, help="each window's length (default: 30)"))
def cmd_variation_assay(args, k):
    # The terminal step, callable: the loop measures a variation once when its experiment closes,
    # and this is a reader's way to re-measure after the after-window has filled.
    from holon.execution import variation

    a = variation.assay(k, args.id, metric=args.metric, days=args.days)
    _out(args, a, "" if a["complete"] else
         f"NOT COMPLETE: {a['reason']} (min_samples={a['min_samples']})")


@command("variation retain", "chair",
         "retain a variation (gate: nothing is retained without a complete assay)",
         arg("id", type=int, metavar="VARIATION_ID"), arg("--class", dest="cls", required=True),
         arg("--carrier", required=True), arg("--consumer", required=True),
         arg("--owner", default=None), arg("--surface", default=None))
def cmd_variation_retain(args, k):
    # The first gate, and the edge into the Record Manifest: retention DECLARES the variation as a
    # class with the assay as its fitness, which is what opens Branch I's census row and expiry
    # condition. The Chair's call, for the same reason `manifest declare` is -- a retained variation
    # adds permanent surface that integrity must watch for as long as it exists.
    from holon.execution import variation

    row = variation.retain(k, args.id, cls=args.cls, carrier=args.carrier,
                           consumer=args.consumer, owner=args.owner, surface=args.surface)
    _out(args, {"variation": row},
         f"{row['id']} retained as {row['manifest_class']}; Agape is already watching it")


@command("variation promote", "chair",
         "graft a retained variation onto the ladder (gates: N successes past a skill, and a reversal)",
         arg("id", type=int, metavar="VARIATION_ID"),
         arg("rung", choices=list(vocab.PROMOTION_RUNGS)),
         arg("--revert", required=True,
             help="how to undo this graft -- the command, or the change, that puts the previous state back"))
def cmd_variation_promote(args, k):
    # Gates 2 and 3 in one call, because they are one act: a graft is a promotion, and a promotion
    # with no recorded reversal is refused before it is written rather than audited afterwards.
    from holon.execution import variation

    row = variation.promote(k, args.id, args.rung, revert=args.revert)
    _out(args, {"variation": row},
         f"{row['id']} grafted at rung {row['rung']}: {row['surface']}. Undo: {row['revert']}")


@command("variation revert", "chair", "undo a graft, using the reversal it recorded",
         arg("id", type=int, metavar="VARIATION_ID"))
def cmd_variation_revert(args, k):
    from holon.execution import variation

    row = variation.revert_graft(k, args.id)
    _out(args, {"variation": row},
         f"{row['id']} reverted from {row['rung']}. Undo was: {row['revert']}")


@command("variation retire", "chair",
         "retire a stated shortfall: its breach is fixed, so it is no longer exploration debt",
         arg("key", metavar="KEY", help="the shortfall's key (`holon variation list` shows them)"),
         arg("--why", default=None, help="what fixed it -- travels with the audit event"))
def cmd_variation_retire(args, k):
    """THE DOOR THE ONLY WRITER LACKED.

    `variation.retire` is the sole writer of a shortfall's `retired` state, and until this command
    no path reached it: the census of `variation.retire` across `holon/`, `tests/` and `adapters/`
    returned the test and nothing else. So the state was unreachable in production, a shortfall
    whose breach had been fixed stayed `open` forever, `record` bumped its `occurrences` on every
    cadence tick, and `unexperimented` counted it as permanent debt. MEASURED LIVE 2026-11-25: 582
    stated shortfalls, 0 experiments, and no state any of them could leave.

    A Chair call, like every other gate in this family: retiring says the breach is GONE, and a body
    must not be able to retire its own stated gap.
    """
    from holon.execution import variation

    row = variation.retire(k, args.key, why=args.why or "")
    _out(args, {"shortfall": row},
         f"{args.key} retired{': ' + args.why if args.why else ''}. "
         f"`variation list --state retired` shows it; a later restatement reopens it as NEW debt")


@command("memory review", "chair", "what memory is due for review: decaying items past their review date",
         arg("--limit", type=int, default=50, help="rows to show, oldest first"))
def cmd_memory_review(args, k):
    # R2: M-7 shipped the writer and not the reader. `[memory] review_days` writes `items.review_by`
    # on every fact and open question, and until this command nothing read it — so the organisation
    # could say "this may be stale" and had no way to ask which ones are. Reporting only: retiring
    # an item is `memory retire`, a Chair call, because an aged fact is a candidate and not a
    # scheduled deletion.
    due = k.memory.due_for_review(args.limit)
    window = int(k.config["memory"].get("review_days", 0) or 0)
    _out(args, due, "\n".join(
        f"{i['review_by'][:10]}  [{i['scope']}] {i['kind']}: {i['content'][:160]}"
        + (f" (mem:{i['id']}; used {i['uses']}x)" ) for i in due)
        or (f"nothing is due for review (review_days={window}"
            + (", nothing is decaying" if window <= 0 else "") + ")"))


@command("memory pin", "chair", "pin an item (every run in its scope sees it)", arg("item_id"))
def cmd_memory_pin(args, k):
    it = k.memory.set_pinned(args.item_id, True)
    _out(args, it, f"{it['id']} pinned")


@command("memory unpin", "chair", "unpin an item", arg("item_id"))
def cmd_memory_unpin(args, k):
    it = k.memory.set_pinned(args.item_id, False)
    _out(args, it, f"{it['id']} unpinned")


@command("memory retire", "chair", "retire an item", arg("item_id"))
def cmd_memory_retire(args, k):
    it = k.memory.retire(args.item_id)
    _out(args, it, f"{it['id']} retired")


@command("memory restore", "chair", "lift an EXPIRY quarantine: the undo for the heartbeat sweep",
         arg("item_id"))
def cmd_memory_restore(args, k):
    # Audit finding 4. `_memory_expiry` quarantines aged items unattended, and the design calls the
    # sweep "reversible by construction" because `Memory.restore` clears the marker. But nothing in
    # `holon memory` could call it, so the undo existed only for whoever can open a Python shell --
    # which is not who gets paged. Chair-actor, like `retire`: the loop acts unattended, the undo is
    # a deliberate act, and only an expiry is lifted (a retired or superseded item was decided).
    it = k.memory.restore(args.item_id)
    _out(args, it, f"{it['id']} restored" if it else "nothing to restore")


@command("memory promote", "chair", "promote an item to a wider scope", arg("item_id"),
         arg("--to", required=True, help="dept:<slug> or org"))
def cmd_memory_promote(args, k):
    it = k.memory.get_item(args.item_id)
    up = k.memory.add_item(args.to, it["kind"], it["content"], f"promoted:{it['id']}", confidence="high")
    if up["action"] == "created":
        # a promoted item carries its provenance edge on every path, not only consolidation (KB-6)
        k.memory.link(f"mem:{up['id']}", f"mem:{it['id']}", "derived_from")
    _out(args, up, f"{up['id']} {up['action']} in {args.to}")


@command("memory state", "chair", "read or set a project's checkpoint", arg("scope"), arg("--summary"),
         arg("--focus"), arg("--next"))
def cmd_memory_state(args, k):
    if any(v is not None for v in (args.summary, args.focus, args.next)):
        st = k.memory.update_state(args.scope, summary=args.summary, current_focus=args.focus, next_steps=args.next)
    else:
        st = k.memory.get_state(args.scope)
    _out(args, st)


@command("dream run", "chair", "an offline hindsight pass over runs nobody re-read",
         arg("--auto-commit", action="store_true",
             help="commit the proposals without review (the default only proposes)"),
         arg("--limit", type=int, default=200))
def cmd_dream_run(args, k):
    out = k.dream.run(auto_commit=args.auto_commit, limit=args.limit)
    if args.json:
        _out(args, out, "")
        return
    _out(args, out, "\n".join(
        [f"dream {out['run_id']}: {out['status']}",
         f"  read {out['records']} run(s), {out['clusters']} cluster(s), "
         f"{out['mutations']} proposal(s), {out['committed']} committed",
         f"  watermark {out['watermark_from'] or '-'} -> {out['watermark_to'] or '-'}"]
        + [f"  [{m['state']}] {m['content']}" for m in out["proposals"]]) or "nothing to review")


@command("dream report", "any", "one dream pass: what it read and what it proposed",
         arg("run_id"))
def cmd_dream_report(args, k):
    out = k.dream.report(args.run_id)
    _out(args, out, "\n".join(
        [f"dream {out['run_id']}: {out['status']} ({out['proposed']} awaiting review)"]
        + [f"  [{m['state']}] {m['operation']}: {m['content']}" for m in out["proposals"]])
        or "no proposals")


@command("dream approve", "chair", "commit one proposal, or every proposal in a pass",
         arg("run_id"), arg("--mutation"))
def cmd_dream_approve(args, k):
    n = k.dream.approve(args.run_id, args.mutation)
    _out(args, {"committed": n}, f"{n} proposal(s) committed")


@command("dream reject", "chair", "refuse one proposal, or every proposal in a pass",
         arg("run_id"), arg("--mutation"))
def cmd_dream_reject(args, k):
    n = k.dream.reject(args.run_id, args.mutation)
    _out(args, {"rejected": n}, f"{n} proposal(s) rejected")


@command("dream revert", "chair", "undo a committed pass: retire the items it created",
         arg("run_id"))
def cmd_dream_revert(args, k):
    n = k.dream.revert(args.run_id)
    _out(args, {"reverted": n}, f"{n} item(s) reverted")


@command("memory rules", "any", "scoped rules: which briefs each one reaches", mutates=False)
def cmd_memory_rules(args, k):
    rows = k.memory.scoped_rules()
    _out(args, rows, "\n".join(
        f"{r['node_id']}  p{r['priority']}  stages={r['stage_globs'] or 'any'}"
        f"  paths={r['path_globs'] or 'any'}  playbooks={r['playbook_globs'] or 'any'}"
        f"\n    {r['content']}" for r in rows) or "no scoped rules")


@command("memory rule", "chair", "scope an item to some briefs: --stage/--path/--playbook, repeatable",
         arg("item_id"), arg("--stage", action="append", default=[]),
         arg("--path", action="append", default=[]), arg("--playbook", action="append", default=[]),
         arg("--priority", type=int, default=0))
def cmd_memory_rule(args, k):
    it = k.memory.add_scoped_rule(args.item_id, stage_globs=args.stage, path_globs=args.path,
                                  playbook_globs=args.playbook, priority=args.priority)
    _out(args, it, f"{it['id']} is now scoped (stages={args.stage or 'any'}, "
                    f"paths={args.path or 'any'}, playbooks={args.playbook or 'any'})")


@command("memory history", "any", "every version of an item, oldest first: who changed it and why",
         arg("item_id"), mutates=False)
def cmd_memory_history(args, k):
    # Fenced like `show`: a version's snapshot holds what the item SAID, and a prior wording can be
    # steering the caller may not read now.
    item = k.memory.get_item(args.item_id)
    scopes = _read_scopes(k, args)
    if scopes is not None and item["scope"] not in scopes:
        from holon.capabilities.context import TRANSFERABLE_KINDS

        if item["kind"] not in TRANSFERABLE_KINDS:
            raise PermissionError(
                f"item {item['id']} is {item['scope']}/{item['kind']}: its history is another "
                f"department's steering")
    vs = k.memory.history(args.item_id)
    _out(args, vs, "\n".join(
        f"{v['created_at'][:16]}  {v['operation']:<9s} {v['version_id']}"
        + (f"  by {v['actor']}" if v.get("actor") else "")
        + (f"  -- {v['rationale']}" if v.get("rationale") else "") for v in vs)
        or "no versions recorded")


@command("memory revert", "chair", "undo one recorded change: restores the content that version replaced",
         arg("version_id"), arg("--reason"))
def cmd_memory_revert(args, k):
    # Chair-actor: a revert rewrites what the organization believes. `record_version` inside revert
    # means the undo is itself recorded, so the trail has no gaps in either direction.
    it = k.memory.revert(args.version_id)
    _out(args, it, f"{it['id']} reverted to its pre-{args.version_id} content")


@command("memory show", "any", "an item: its content, weight, and its provenance graph", arg("item_id"),
         mutates=False)
def cmd_memory_show(args, k):
    it = k.memory.get_item(args.item_id)
    # A REFUSAL, not a silent empty: `show` is how a person checks whether a row exists, and an
    # employee asking for another department's constraint must be told the fence is why.
    scopes = _read_scopes(k, args)
    if scopes is not None and it["scope"] not in scopes:
        from holon.capabilities.context import TRANSFERABLE_KINDS

        if it["kind"] not in TRANSFERABLE_KINDS:
            raise PermissionError(
                f"item {it['id']} is {it['scope']}/{it['kind']}: another department's steering is "
                f"not yours to read (yours: {', '.join(scopes)})")
    links = {r["rel"]: [] for r in k.mconn.execute(
        "SELECT rel FROM links WHERE from_ref=? OR to_ref=?", (f"mem:{it['id']}",) * 2)}
    for r in k.mconn.execute(
            "SELECT from_ref, to_ref, rel FROM links WHERE from_ref=? OR to_ref=?",
            (f"mem:{it['id']}",) * 2):
        end = r["to_ref"] if r["from_ref"] == f"mem:{it['id']}" else r["from_ref"]
        links.setdefault(r["rel"], []).append(end)
    lineage = [(r[0], r[1], r[2]) for r in k.mconn.execute(
        "WITH RECURSIVE back(id, content, rel) AS ("
        " SELECT superseded_by, content, 'supersedes' FROM items WHERE id=?"
        " UNION ALL SELECT i.superseded_by, i.content, 'supersedes' FROM items i JOIN back b ON i.id=b.id"
        " WHERE i.superseded_by IS NOT NULL) SELECT id, substr(content,1,120), rel FROM back",
        (it["id"],))]
    _out(args, {**it, "links": links, "superseded_chain": lineage},
         f"{it['id']} [{it['scope']}/{it['kind']}] (confidence: {it['confidence']}; uses: {it['uses']}"
         + ("; pinned" if it["pinned"] else "") + ")\n"
         + (it["content"] or "")
         + "\n" + "\n".join(f"{rel}: {', '.join(refs)}" for rel, refs in links.items()))


@command("recall", "any", "one joined answer from the organization's knowledge: memory, episodes, skills, "
         "playbooks. Answers a markdown STRING -- a `markdown` key holding the whole answer as prose, "
         "not rows -- the one command whose payload is prose, because the answer is prose; every "
         "other --json command returns an object or an array of rows",
         arg("question"), arg("--limit", type=int, default=6), arg("--dept"), mutates=False)
def cmd_recall(args, k):
    """R-1, the join surface: the pull-mode counterpart of the context bundle. Deterministic and
    budgeted; every source is a read the kernel already owns. `--dept` (defaulted to an employee
    principal's own department) adds the department skill layer to the scan — where a pool's
    playbooks live — so a rubric line is findable without knowing the playbook's name."""
    q, out = args.question, []
    dept = args.dept
    if dept is None and args.principal.kind == "employee":
        dept = k.org.employee(args.principal.employee_id)["dept"]
    items = _fenced(k.memory.search(q, limit=args.limit), _read_scopes(k, args))
    if items:
        out.append("## Memory\n\n" + "\n".join(
            f"- [{i['scope']}/{i['kind']}] {i['content']} (mem:{i['id']}; confidence: {i['confidence']}"
            + (f"; provenance: {i['provenance']}" if i.get("provenance") else "") + ")" for i in items))
    eps = k.memory.search_episodes(q, limit=max(3, args.limit // 2))
    _scopes = _read_scopes(k, args)
    if _scopes is not None:
        eps = [e for e in eps if e["scope"] in _scopes]
    if eps:
        out.append("## Past work\n\n" + "\n".join(
            f"- {e['ts'][:10]} [{e['scope']}] {e['digest']}" + (f" (task:{e['task_id']})" if e.get("task_id") else "")
            for e in eps))
    hits = k.skills.search(q, limit=args.limit, dept=dept)
    if hits:
        out.append("## Skills and playbooks (protocol + rubric)\n\n" + "\n".join(f"- {h}" for h in hits))
    # F3: the law lived in the other store and no query joined them. `recall` already joins memory,
    # episodes, skills, playbooks and gold standards; the knowledge bases — the distribution's own
    # INTENT, BYLAWS, CONTRACT and AGENTS — join it too, as their `ask` hits with path:lines, so one
    # call answers both "what did we learn" and "what is the rule" (2026-10-21 reachability audit).
    law = k.kb_search(q, limit=max(2, args.limit // 2))
    if law:
        out.append("## Knowledge bases (the distribution's own law, by path:lines)\n\n" + "\n".join(f"- {h}" for h in law))
    gold = []
    try:
        from holon.capabilities.memory import fts_query
        terms = [w.strip('"') for w in fts_query(q).split(" OR ")]
        for r in k.wconn.execute(
                "SELECT w.id AS work_id, o.summary FROM outputs o JOIN tasks w ON w.id=o.task_id"
                " WHERE o.stage='execute' AND o.outcome='pass' AND o.summary IS NOT NULL"
                " ORDER BY o.created_at DESC LIMIT 200"):
            if any(t in (r["summary"] or "").lower() for t in terms):
                gold.append(dict(r))
            if len(gold) >= 3:
                break
    except sqlite3.Error:
        gold = []
    if gold:
        out.append("## Verified results (gold standards)\n\n" + "\n".join(
            f"- {g['work_id']}: {(g['summary'] or '')[:200]}" for g in gold))
    # R-2's sensor: the recall records what it found, and surfaced items gain their use
    # The read-only door is a promise about the session, not only about the stores: a recall that
    # writes its sensor row is a write, so under `--mode ro` the sensor is skipped rather than the
    # read failing (measured 2026-11-04: the native tool's recall returned "attempt to write a
    # readonly database" and the answer was lost after it had already been computed).
    if not k.readonly:
        k.memory.log_recall(q, items=len(items), episodes=len(eps), skills=len(hits), gold=len(gold))
        k.memory.mark_used([i["id"] for i in items], run_id=None)
    if not out:
        _out(args, [], "no matches in memory, episodes, skills, playbooks or gold standards")
        return
    text = f"# Recall: {q}\n\n" + "\n\n".join(out)
    _out(args, {"markdown": text}, text)


@command("law show", "any", "the distribution's law docs (read-only): intent, bylaws, contract", arg("doc", choices=("intent", "bylaws", "contract")),
         mutates=False)
def cmd_law_show(args, k):
    """R-5: agents stop depending on possibly-stale distilled copies for constitutional questions;
    the served file is the distribution's own doc, so no second copy exists to drift."""
    path = {"intent": "docs/INTENT.md", "bylaws": "docs/BYLAWS.md", "contract": "docs/CONTRACT.md"}[args.doc]
    p = Path(__file__).resolve().parents[1] / path
    if not p.exists():
        # `NotFound`, for the reason spelled out at `playbook show`: one class for one event.
        from holon.execution.work import NotFound
        raise NotFound(f"the distribution ships no {path}")
    _out(args, {"path": path, "markdown": p.read_text()}, p.read_text())


@command("memory context", "any", "preview the context bundle a stage would receive", AS, arg("task_id"),
         arg("--budget", type=int), mutates=False)
def cmd_memory_context(args, k):
    from holon.capabilities.context import compile_context
    emp = k.org.employee(args.as_) if args.as_ else None
    md, meta = compile_context(k.home, k.work, k.memory, args.task_id,
                               budget=args.budget or int(k.config["context"]["budget_chars"]),
                               recall_floor=int(k.config["context"]["recall_floor_chars"]),
                               employee=emp,
                               predecessors=k.org.predecessors(emp["id"]) if emp else None)
    _out(args, {"markdown": md, **meta}, md)


# ── bylaws and governance ─────────────────────────────────────────────────
@command("charter authority", "any", "who may approve which grade (--set-for: Chair only)",
         arg("--set-for", help="approver to set: chair or emp:<id>"), arg("--task-class", default="*"),
         arg("--max-grade", default="G1"), arg("--reason", default="set by the Chair"),
         mutates=False)
def cmd_charter_authority(args, k):
    if args.set_for:
        # The one write on an otherwise-read command. `--mode ro` refused the WHOLE command before
        # this (the mutates default), so a read-only agent could not read the authority table at
        # all — the fix is to refuse the write HERE, not to let it through. An unguarded write on a
        # read-only connection surfaces as a raw `sqlite3.OperationalError` from deep inside
        # `set_authority`, which reads as a kernel fault rather than as the door doing its job.
        # The permission check comes FIRST: an employee who is refused for being an employee must
        # be told that, not that the connection is read-only. Both refuse; only one is the reason.
        if args.principal.kind != "chair":
            raise PermissionError("only the Chair sets authority")
        if k.readonly:
            raise PermissionError("--mode ro: the authority table is read-only here; drop --mode ro to set it")
        r = k.set_authority(args.set_for, args.task_class, int(args.max_grade.upper().lstrip("G")), args.reason)
        if not r["applied"]:
            print(f"widening needs approval: proposal {r['proposal']} -> {r['approver']}", file=sys.stderr)
    rows = k.org.authority_table()
    _out(args, rows, "\n".join(f"{r['approver']:<34} {r['task_class']:<16} up to G{r['max_grade']}  ({r['reason']})"
                               for r in rows))


@command("charter autonomy", "any", "effective autonomy policy per department (holon.toml [autonomy])",
         mutates=False)
def cmd_charter_autonomy(args, k):
    rows = [{"dept": d["slug"], **k.org.policy(d["slug"])} for d in k.org.depts()]
    org = {"dept": "(organization)", **k.org.policy()}
    _out(args, [org] + rows, "\n".join(
        f"{r['dept']:<16} {r['mode']:<11} widen→{r['widen_approver']:<6} earned≤G{r['auto_promote_cap']} "
        f"after {r['promote_after']}  verify trusted G0: {r['verify_sample_rate']:.0%} (trusted after "
        f"{r['trusted_after']})  audit {r['audit_sample_permille'] / 10:.0f}%" for r in [org] + rows))


def _skill_dept(args, k) -> str | None:
    if args.dept:
        return args.dept
    me = _me(args, k, required=False) if "as_" in args.__dict__ else None
    return k.org.employee(me)["dept"] if me else None


@command("skill list", "any", "skills available (an employee's own with --as)", AS, arg("--dept"),
         arg("--role", choices=list(vocab.ROLES), help="only skills for this role"),
         mutates=False)
def cmd_skill_list(args, k):
    dept = _skill_dept(args, k)
    rows = k.skills.catalog(dept, args.role)
    me = _me(args, k, required=False)
    if me:
        e = k.org.employee(me)
        mine = {"holon-employee", "holon-collaboration", "holon-memory"} | {f"holon-{r}" for r in e["roles"]} \
            | set(e["skills"] or [])
        rows = [m for m in rows if m["name"] in mine]
    _out(args, rows, "\n".join(f"{m['name']:<24} {m.get('kind', '?'):<10} {m['source']:<14} "
                               f"{','.join(m.get('roles') or [])}\n    {m.get('description', '')[:140]}" for m in rows)
         or "no skills")


@command("skill show", "any", "print a skill file", AS, arg("name"), arg("file", nargs="?", default="SKILL.md"),
         arg("--dept"), mutates=False)
def cmd_skill_show(args, k):
    layer, path = k.skills.resolve(args.name, args.file, _skill_dept(args, k))
    _out(args, {"layer": layer, "path": str(path), "text": path.read_text()}, path.read_text())


@command("skill path", "any", "where a skill file resolves", AS, arg("name"),
         arg("file", nargs="?", default="SKILL.md"), arg("--dept"), mutates=False)
def cmd_skill_path(args, k):
    layer, path = k.skills.resolve(args.name, args.file, _skill_dept(args, k))
    _out(args, {"layer": layer, "path": str(path)}, str(path))


@command("skill invoke", "any", "render a skill for an employee and record the use", AS, arg("name"),
         arg("file", nargs="?", default="SKILL.md"), arg("--dept"))
def cmd_skill_invoke(args, k):
    r = k.invoke_skill(args.name, args.file, _me(args, k, required=False), args.dept)
    _out(args, r, r["text"])


# ── the instance's own configuration (holon.toml) ──────────────────────────

@command("config show", "chair", "the effective configuration: every key, its value, and whether holon.toml "
         "sets it or the kernel's default applies", mutates=False)
def cmd_config_show(args, k):
    from holon.execution import config as config_mod
    value = config_mod.read(k.home)
    _out(args, value,
         "\n".join(f"[{section}] {key} = {row['value']!r} ({row['source']})"
                   for section, row in sorted(value["sections"].items())
                   for key, row in sorted(row.items()) if row["type"] != "table"))


@command("config set", "chair", "set one configuration key in holon.toml (the value is typed by the "
         "value already in force, and the file is re-parsed before the change is accepted)",
         arg("section"), arg("key"), arg("value", help="the new value: a number, true/false, "
                                           "a JSON list, or text"))
def cmd_config_set(args, k):
    from holon.execution import config as config_mod
    try:
        r = config_mod.set_key(k.home, args.section, args.key, args.value)
    except config_mod.ConfigError as e:
        raise ValueError(str(e)) from e
    _out(args, r, f"[{r['section']}] {r['key']} = {r['value']!r} (was {r['previous']!r})")


@command("skill fork", "chair", "copy a skill (or one file) into the instance or --dept layer to tailor it",
         arg("name"), arg("--file", path=True), arg("--dept"))
def cmd_skill_fork(args, k):
    written = k.skills.fork(args.name, args.dept, args.file)
    _out(args, [str(p) for p in written], "\n".join(f"forked {p}" for p in written) or "already tailored")


@command("skill promote", "chair",
         "distill a department's own skill into the organization layer, where every department "
         "resolves it (the upward half of `skill fork`)",
         arg("name"), arg("--dept", required=True), arg("--force", action="store_true",
                                                        help="replace the organization layer's copy"))
def cmd_skill_promote(args, k):
    written = k.skills.promote(args.name, args.dept, args.force)
    _out(args, {"name": args.name, "dept": args.dept, "written": [str(p) for p in written]},
         "\n".join(f"promoted {p}" for p in written)
         + f"\nevery department now resolves {args.name} from the organization layer"
           f" (distilled from {args.dept})")


@command("skill audit", "any",
         "the distillation queue: skills tailored in more than one department, and whether the "
         "organization layer already carries them (the redundancy `cap audit` cannot see)",
         mutates=False)
def cmd_skill_audit(args, k):
    rows = k.skills.duplicates()
    lines = [f"  {r['name']:<28} {r['kind'] or '?':<10} {', '.join(r['depts'])}"
             + ("  [org layer carries it]" if r["org"] else "  -> holon skill promote "
                                                           f"{r['name']} --dept {r['depts'][0]}")
             for r in rows]
    _out(args, rows, f"{len(rows)} skill(s) tailored in more than one department\n"
                     + ("\n".join(lines) if lines else "  nothing is duplicated across departments"))


@command("skill new", "chair", "scaffold a new skill in the instance (or --dept) layer", arg("name"),
         arg("--kind", required=True, choices=list(vocab.SKILL_KINDS)), arg("--description", required=True),
         arg("--roles"), arg("--dept"))
def cmd_skill_new(args, k):
    p = k.skills.new(args.name, args.kind, args.description, args.roles.split(",") if args.roles else None, args.dept)
    _out(args, {"path": str(p)}, f"created {p}")


@command("skill check", "any", "validate every skill (frontmatter, links, roles)", arg("--dept"), mutates=False)
def cmd_skill_check(args, k):
    problems = k.skills.check(args.dept, list(vocab.ROLES))
    _out(args, {"problems": problems}, "\n".join(problems) or f"{len(k.skills.names(args.dept))} skills ok")
    return 1 if problems else 0


@command("skill export", "chair", "write resolved, rendered skills to a directory a harness loads skills from",
         arg("--to", required=True, path=True), arg("--name", action="append"), arg("--dept"))
def cmd_skill_export(args, k):
    # exported skills serve every instance and run: `$HOLON` is the kernel command each run exports, and
    # pull-mode sessions fall back to `holon` on PATH with HOLON_HOME set
    # registered: when a verified skill change lands, the kernel refreshes this directory too
    out = k.export_skills(Path(args.to).expanduser(), {"holon": EXPORTED_HOLON}, args.name or None, args.dept)
    _out(args, [str(p) for p in out], "\n".join(f"exported {p}" for p in out))


@command("contract schemas", "any", "the result contract as JSON Schemas (--write DIR to publish)",
         arg("--write", metavar="DIR", path=True), arg("--stage", choices=list(vocab.STAGES)), mutates=False)
def cmd_contract_schemas(args, k):
    from holon.core import contract
    stages = [args.stage] if args.stage else list(vocab.STAGES)
    if args.write:
        # **A READ-ONLY CONNECTION MUST NOT WRITE, INCLUDING TO A PATH IT NAMES.** This command is
        # `mutates=False` because its default branch is a pure read, and `--mode ro` therefore let
        # the WHOLE command through -- including `--write`, which does `mkdir` plus `write_text` on
        # a caller-named directory. Measured 2026-11-16: an employee key with `--mode ro` wrote 7
        # schema files, while the MCP fence blocks this same command for exactly this hazard -- so
        # the CLI door was wider than the broker's for one risk. Refusing the write HERE rather
        # than flipping `mutates=True` follows `charter authority`: a read-only agent must still be
        # able to READ the schemas, and refusing the whole command would take that away.
        if k.readonly:
            raise PermissionError("--mode ro: --write publishes files; drop --mode ro to write them")
        d = Path(args.write)
        d.mkdir(parents=True, exist_ok=True)
        for s in stages:
            (d / f"{s}-result.schema.json").write_text(contract.schema_text(s))
        _out(args, {"written": [str(d / f"{s}-result.schema.json") for s in stages]}, f"wrote {len(stages)} schemas")
        return
    _out(args, {s: contract.json_schema(s) for s in stages})


# ── integrity ─────────────────────────────────────────────────────────────
@command("audit samples", "any", "employee approvals sampled for the Chair to re-judge",
         arg("--all", action="store_true"), mutates=False)
def cmd_audit_samples(args, k):
    rows = k.audit_samples(pending_only=not args.all)
    _out(args, rows, "\n".join(f"{r['task_id']}  G{r['grade']} approved by {r['approver']}: {r['title']}"
                               + (f"  [{r['verdict']}]" if r["verdict"] else "") for r in rows)
         or "no audit samples pending")


@command("audit judge", "chair", "re-judge a sampled approval", arg("ref"), arg("verdict", choices=["agree", "disagree"]),
         arg("--note", required=True))
def cmd_audit_judge(args, k):
    out = k.judge_sample(args.ref, args.verdict, args.note)
    ch = out["authority_change"]
    # A DEMOTION MOVES THE PLANS THAT APPROVER WAS HOLDING, and the operator has to be able to see
    # which. Reporting only the grade change reads as "one number moved" when in fact every
    # grade-3 plan that person was holding has just been re-addressed to someone else -- measured
    # live 2026-11-24: 108 of them.
    moved = (ch or {}).get("re_routed") or []
    _out(args, out, f"{out['approval']}: {args.verdict}" + (
        f"; authority {ch['from']}→{ch['to']}" if ch else "")
        + (f"; re-routed {len(moved)} approval(s): "
           + ", ".join(f"{m['approval']} → {m['to']}" for m in moved) if moved else ""))


@command("events", "any", "the audit trail", arg("--id"), arg("--limit", type=int, default=30), mutates=False)
def cmd_events(args, k):
    ev = k.work.events(args.id, args.limit)
    _out(args, ev, "\n".join(f"{e['ts'][:19]} {e['entity']} {e['entity_id']} {e['from_status'] or '-'} -> "
                             f"{e['to_status'] or '-'} by {e['actor']}" + (f": {e['note']}" if e["note"] else "")
                             for e in ev))


@command("drivers", "any", "available harness drivers", mutates=False)
def cmd_drivers(args, k):
    from holon.execution import drivers
    ds = drivers.available(k.home)
    _out(args, {n: {"source": d.source, "stages": d.stages} for n, d in ds.items()},
         "\n".join(f"{n:<16} {d.source}" for n, d in ds.items()))


@command("scope", "any", "what each department's employees may reach beyond their work's workdir ([scope])",
         arg("--dept"), mutates=False)
def cmd_scope(args, k):
    out = [k.scope(args.dept)] if args.dept else k.scopes()
    lines = [f"{s['name']:<12} roots={s['roots'] or '-'} read_roots={s.get('read_roots') or '-'} "
             f"commands={s['commands'] or '-'} act_commands={s['act_commands'] or '-'}" for s in out]
    _out(args, {"fingerprint": k.scope_fingerprint(), "scopes": out},
         "\n".join(lines) + f"\nfingerprint {k.scope_fingerprint()} (harness sandboxes built from it must match: "
                            "re-run the adapter installer after changing [scope])")


@command("route", "any", "which department's reach owns a path ([scope] roots; the deepest root wins)", arg("path"),
         mutates=False)
def cmd_route(args, k):
    # the writable reach only: a pooled root is its unit owner's work (R-06), so no pooling
    # department "owns" it — writes there are a msg request, never a routed department's
    target = Path(args.path).expanduser().resolve()
    best = None
    for s in k.scopes():
        for r in s["roots"]:
            root = Path(r).resolve()
            if target.is_relative_to(root) and (best is None or len(root.parts) > len(best[1].parts)):
                best = (s["name"], root)
    data = {"path": str(target), "scope": best[0] if best else None, "root": str(best[1]) if best else None}
    _out(args, data, f"{target}: {best[0]} (via {best[1]})" if best else f"{target}: no department's reach covers it")
    return 0 if best else NOTHING


@command("metrics", "any", "the feedback loops' sensors, each with its counter-metric", arg("--dept"),
         arg("--days", type=int, default=30), mutates=False)
def cmd_metrics(args, k):
    m = k.metrics(args.dept, args.days)
    lines = [f"{m['dept']} — last {m['days']} days"]
    # G7's split: the memory telemetry is STATISTICAL, so it reports here and never gates. `doctor`
    # carries the structural half (FTS parity, cycles, dangling links, plaintext secrets) because
    # those have one right answer; a ratio moves as the corpus grows and would make a healthy
    # instance with a large wiki read red.
    from holon.integrity import metrics as _mem

    mm = _mem.run(k.mconn, args.dept)
    b, t, d = mm["borges"], mm["tentative"], mm["dream"]
    lines += [
        "",
        f"memory ({mm['dept']})",
        f"  items                    {b['items']} live, {b['total_bytes']} bytes, "
        f"{b['distinct_items']} distinct",
        f"  borges ratio             {b['ratio']} (1.0 = the map is exactly the territory)",
        f"  tentative age            {t['mean_age_days']}d mean, {t['oldest_days']}d oldest "
        f"({t['items']} open question(s))",
        f"  dream precision          {d['precision'] if d['precision'] is not None else '-'} "
        f"({d['committed']}/{d['proposed']} over {d['runs']} run(s))",
    ]
    for key, v in m.items():
        if isinstance(v, dict) and "value" in v:
            lines.append(f"  {key:<26} {v['value'] if v['value'] is not None else '-':<10} (counter: {v['counter']})")
    lines.append(f"  backlog                    {m['backlog']['ready_stages']} ready, oldest "
                 f"{m['backlog']['oldest_age_h'] or '-'}h")
    if m.get("budget"):
        b = m["budget"]
        # Two numbers, because they are two ceilings: attempts (the runaway bound) and results
        # (the budget of work delivered). Printing only one of them made the dashboard read as
        # "the department is busy" when it had produced nothing at all.
        lines.append(f"  budget                     running {b['running']}/{b['max_running_per_dept'] or '∞'}, "
                     f"last 24h {b['results_last_24h']}/{b['max_results_per_dept_per_day'] or b['max_runs_per_dept_per_day'] or '∞'} "
                     f"results, {b['runs_last_24h']}/{b['max_runs_per_dept_per_day'] or '∞'} started")
    lines.append("  cycle time (h) by stage    " + (", ".join(f"{s}={h}" for s, h in m["cycle_time_h_by_stage"].items())
                                                    or "-"))
    # The lane mix is the one number that says how much of this department's work is token-less,
    # and nothing printed it: `holon metrics` skipped every entry without a `value` key, so the
    # number BYLAWS §10 promises was computed on every tick and read by nobody.
    lines.append("  work by lane               " + (", ".join(f"{lane or 'unset'}={n}"
                                                             for lane, n in sorted(m["work_by_lane"].items(),
                                                                                   key=lambda kv: -kv[1]))
                                                    or "-"))
    _out(args, m, "\n".join(lines))


@command("lint", "any", "check the distribution and instance artifacts: schema, references, bindings, depth, "
                        "redundancy, agnosticism, tables", arg("--pack", action="append", help="only these packs"),
         arg("--strict", action="store_true",
             help="warnings fail too (an overlay's `scrub.*` findings are not: they are the "
                  "operator context AGENTS.md places here)"),
         arg("--owner", choices=("kernel", "operator", "chair", "peer"),
             help="only findings whose subject this owner may close. `--owner kernel` is the local "
                  "gate: at 2026-11-20 it returns nothing, because no finding in this tree is a "
                  "kernel defect. The label is on every finding; this is its caller"),
         mutates=False)
def cmd_lint(args, k):
    from holon.integrity import lint
    findings = lint.run(k, args.pack)
    if args.owner:
        findings = [f for f in findings if f.get("owner") == args.owner]
    errors = [f for f in findings if f["severity"] == "error"]
    warns = [f for f in findings if f["severity"] == "warning"]
    # `by_owner` is what this summary prints. It shipped with no caller -- a grouping function for a
    # label nothing read, which is the defect class this whole programme keeps finding, in the very
    # commit that introduced the label.
    grouped = lint.by_owner(findings)
    tally = "  ".join(f"{name} {len(rows)}" for name, rows in
                      sorted(grouped.items(), key=lambda kv: -len(kv[1])))
    _out(args, {"errors": len(errors), "warnings": len(warns), "findings": findings,
                "by_owner": {n: len(r) for n, r in grouped.items()}},
         "\n".join(f"{f['severity'][:4].upper()} {f['rule']:<22} {f['where']}: {f['message']}"
                   for f in findings)
         + f"\n{len(errors)} errors, {len(warns)} warnings"
         + (f"\nby owner: {tally}" if grouped else ""))
    return 1 if errors or (args.strict and lint.strict_fails(warns)) else 0


@command("queues", "any", "read-only depth at the five chokepoints, plus outcomes by department: the "
         "denominators every other ranking needs. It COUNTS and never writes -- an empty instance "
         "reads zero, not an error, because a chokepoint that cannot be measured is the finding",
         mutates=False)
def cmd_queues(args, k):
    """R4: the instrumentation the audits kept finding [UNCONFIRMED].

    Every ranking this programme has produced -- which ruling first, which drive is starved, whether
    the arbiter is needed -- rested on queue depth nobody had counted. This is the counter. It is
    deliberately narrow: five chokepoints, one outcome table, and an explicit statement of what it
    CANNOT see (the broker's request path is not persisted, and no table links work to a unit).
    """
    import time
    conn = k.wconn
    one = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
    now = int(time.time())

    # A staged task's live statuses are ready/claimed (the schema's CHECK forbids 'open' on a
    # staged row); an unstaged one is open. Measured on the live instance while writing the guard:
    # approve work reads 'ready', so a query counting ('open','claimed') reported 0 with two
    # approvals actually waiting on the Chair.
    # THE SAME DERIVATION `holon status` USES, BECAUSE THE LABEL NAMES THE CHAIR. This counted
    # `stage='approve' AND status IN ('ready','claimed')` -- every approve stage, whoever it is
    # assigned to -- and then printed it as "waiting on the Chair". Measured live 2026-11-23:
    # 254 by that query against 252 by `awaiting_approval(vocab.CHAIR)`, because two of them were
    # assigned to employees, who do sign their own G1 work. So the two surfaces disagreed by two on
    # a number both labelled the same way, and the larger one was attributed to the wrong person.
    #
    # `awaiting_approval` is the kernel's own answer to "what is the Chair's to sign", and
    # `holon status` reads it; taking the count from the same place means a reader who checks one
    # against the other finds them equal.
    approve = len(k.work.awaiting_approval(vocab.CHAIR))
    # The employee-assigned approvals are a DIFFERENT queue with a different owner, so they are
    # counted separately rather than folded in: 2 G1 approvals sit with employees and are theirs.
    # THE TWO COUNTS MUST COME FROM THE SAME POPULATION. `approve` is `awaiting_approval`, which
    # JOINs the parent work; subtracting it from an UNJOINED count means any approve row whose parent
    # is gone -- orphaned, invisible to `awaiting_approval` -- is reported as "more with employees,
    # who sign their own". Found by the round-100 external review. Measured at the time: 265 vs 265,
    # so 0 orphans and the bug was LATENT -- fixed while it is cheap, because the day an orphan
    # appears this line invents an employee who does not exist.
    _emp_approve = one("SELECT COUNT(*) FROM tasks a JOIN tasks w ON w.id = a.parent_id "
                       "WHERE a.stage = 'approve' AND a.status IN ('ready', 'claimed')") - approve
    incidents = one("SELECT COUNT(*) FROM tasks WHERE task_class = 'incident' AND status = 'open'")
    inc_by_class = list(conn.execute(
        "SELECT COALESCE(task_class, '(none)'), COUNT(*) FROM tasks "
        "WHERE task_class = 'incident' AND status = 'open' GROUP BY 1 ORDER BY 2 DESC"))
    leases = one("SELECT COUNT(*) FROM runs WHERE status = 'running' AND lease_until > ?", now)
    outbox = one("SELECT COUNT(*) FROM messages WHERE ack_required = 1 AND acked_at IS NULL")
    open_by_stage = list(conn.execute(
        "SELECT COALESCE(stage, '(work)'), COUNT(*) FROM tasks "
        "WHERE status IN ('open', 'ready', 'claimed') GROUP BY 1 ORDER BY 2 DESC"))
    outcomes = list(conn.execute(
        "SELECT COALESCE(t.dept_id, '(none)'), r.status, COUNT(*) FROM runs r "
        "LEFT JOIN tasks t ON t.id = r.task_id GROUP BY 1, 2 ORDER BY 3 DESC"))
    depts = {d: n for d, n in conn.execute("SELECT id, name FROM departments")}

    def dept(d):
        return f"{depts.get(d, d)}"

    data = {
        "chokepoints": {
            "chair_approve": approve,
            "employee_approve": _emp_approve,
            "incidents_open": incidents,
            "claim_leases_live": leases,
            "notify_unacked": outbox,
            "broker_requests": None,  # not persisted: served and forgotten by design
        },
        "incidents_by_class": {k: v for k, v in inc_by_class},
        "open_work_by_stage": {k: v for k, v in open_by_stage},
        "outcomes_by_department": [
            {"department": dept(d), "status": st, "runs": n} for d, st, n in outcomes],
        "not_visible": [
            "broker_requests: the broker serves over a socket and persists nothing",
            "per-unit outcomes: no table links a run to a unit (runs reach tasks, tasks reach "
            "departments); the 32 declared units have 64 services and no invocation counter",
        ],
    }
    lines = ["queues (read-only)", "",
             f"  chair approve            {approve} waiting on the Chair"
             + (f" ({_emp_approve} more with employees, who sign their own)"
                if _emp_approve else ""),
             f"  incidents open           {incidents}"]
    for cls, n in inc_by_class[:6]:
        lines.append(f"      {n:>4}  {cls}")
    lines += [
        f"  claim leases live        {leases} running against a live lease",
        f"  notify unacked           {outbox} requiring an ack",
        "  broker requests          not persisted (served and forgotten)",
        "",
        "open work by stage       " + (", ".join(f"{s}={n}" for s, n in open_by_stage) or "-"),
        "outcomes by department   (runs; a department with failures and no successes is the "
        "starvation signal)",
    ]
    for d, st, n in outcomes[:12]:
        lines.append(f"      {n:>4}  {st:<10} {dept(d)}")
    _out(args, data, "\n".join(lines))


@command("doctor", "any", "check the instance's live state: integrity, invariants, audit chain, security, and the "
         "operationalization backstops (schedule.unstaffed, schedule.workdir, schedule.nowake, artifacts.dangling). "
         "It REPORTS the smoke verdicts, so it answers 'is this instance healthy' without re-running them; "
         "`holon smoke` re-runs them (and writes the cache), which is worth its ~50s only when you need a "
         "fresh reading rather than the last one. Under `--mode ro` a `smoke.verdicts` finding names when they "
         "were measured",
         arg("--cold-start", action="store_true",
             help="ask the other question: is this instance actually stood up (boundary, "
                  "departments, people, a dispatch that landed), not merely consistent"),
         mutates=False, readonly=True)
def cmd_doctor(args, k):
    from holon.integrity import doctor
    # A cold install asks a different question, and the ordinary doctor cannot answer it: a
    # fresh instance is CONSISTENT and EMPTY, so it reports clean. Measured 2026-11-14.
    findings = doctor.cold_start(k) if args.cold_start else doctor.run(k)
    errors = [f for f in findings if f["severity"] == "error"]
    _out(args, {"errors": len(errors), "findings": findings},
         "\n".join(f"{f['severity'][:4].upper()} {f['check']:<22} {f['message']}" for f in findings)
         + f"\n{len(errors)} errors, {len(findings) - len(errors)} warnings")
    return 1 if errors else 0


@command("watchdog", "any", "an OUT-OF-TICK liveness check: if the heartbeat's clock (.clock/last_tick) "
         "has stopped, open an incident the dead tick could not open for itself. Meant to run on its OWN "
         "timer, independent of `holon tick`, so a wedged or crash-looping heartbeat still reaches the "
         "Chair. Silent and exit 0 when the clock is fresh; exit 1 when it opened an incident",
         mutates=True)
def cmd_watchdog(args, k):
    out = k.watchdog()
    hb = out.get("heartbeat")
    if hb in ("stale", "unreadable"):
        inc = (out.get("incident") or {}).get("incident")
        _out(args, out,
             f"the heartbeat's clock is {hb} (last_tick {out.get('age_min')} min old): "
             + (f"opened incident {inc}" if inc else "an incident for this is already open"))
        return 1
    _out(args, out, f"the heartbeat's clock is {hb}")


@command("backup", "chair", "a consistent copy of this instance (databases, config, skills, bylaws; never secrets)",
         arg("--to", required=True, metavar="DIR", path=True), arg("--with-runs", action="store_true", help="include run directories"))
def cmd_backup(args, k):
    from holon.integrity import backup
    out = backup.backup(k, args.to, args.with_runs)
    _out(args, out, f"backed up {out['files']} files to {out['path']}")


@command("gc", "chair", "collect what [retention] says is expired: run directories of closed work "
         "(a gold standard's and a judged run's result.json and trajectory.json are kept) and old "
         "messages. Dry run by default; --apply refuses without a recent backup",
         arg("--apply", action="store_true"), arg("--force", action="store_true",
         help="delete even without a recent backup (the Chair's call)"))
def cmd_gc(args, k):
    from holon.integrity import gc
    p = gc.plan(k)
    if not args.apply:
        _out(args, p, f"{len(p['run_dirs'])} run directories, {p['messages']} messages "
                      f"(dry run; --apply collects them)")
        return
    out = gc.apply(k, p, force=args.force)
    _out(args, out, f"removed {out['run_dirs_removed']} run directories "
                    f"({out['run_dirs_trimmed_to_kept_files']} trimmed to their kept files), "
                    f"{out['messages_deleted']} messages")


@command("keys list", "chair", "the Chair key files in the default key dir, and which belong to this "
         "instance -- a scratch instance's key outlives it; deletion is yours, by hand",
         arg("--orphans", action="store_true", help="only the files this instance does not claim"),
         mutates=False)
def cmd_keys_list(args, k):
    d = Path("~/.config/holon/keys").expanduser()
    mine = Path(k.auth.chair_key_path()).name
    files = sorted(d.glob("*.chair")) if d.is_dir() else []
    rows = [{"file": f.name, "instance": f.stem, "size": f.stat().st_size,
             "mtime": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat()[:19],
             "this_instance": f.name == mine} for f in files]
    if args.orphans:
        rows = [r for r in rows if not r["this_instance"]]
    _out(args, rows, "\n".join(f"{r['file']}  {r['size']}B  {r['mtime']}"
                                + ("" if r["this_instance"] else "  (no local instance claims it)")
                                for r in rows) or "no key files")


@command("keys secure", "chair", "enforce the key dir's invariant: dir 0700, every key 0600, no "
         "extended ACL -- measured live 2026-11-23, the dir was 0770 with a DEFAULT ACL granting the "
         "agent user rwx, so a chmod alone lasted until the next key is minted. Dry run unless "
         "--apply", arg("--apply", action="store_true"), mutates=False)
def cmd_keys_secure(args, k):
    from holon.integrity import keys as keys_mod
    out = keys_mod.secure(k, apply=args.apply)
    before = out["before"]
    after = out.get("after") or {}
    mode_line = (f"  dir mode {before['dir_mode']} -> {after.get('dir_mode')}"
                 if args.apply else f"  dir mode {before['dir_mode']} (dry run)")
    _out(args, out, "\n".join(
        [f"key dir {out['dir']}", mode_line, f"  files {len(before['files'])}",
         (f"  {len(out['changed'])} changes applied" if args.apply else "  nothing changed"),
         *[f"  ! {e}" for e in out["errors"]],
         "  acl: " + (after.get("dir_acl") or before["dir_acl"])]))


@command("keys gc", "chair", "collect Chair key files no live instance claims (a key whose own "
         "instance database is still here is live, wherever the sweep runs from): they move to "
         "keys.quarantine/, so a recovery is a mv",
         arg("--keep", action="append", default=[], help="a key file to keep, by name (repeat)"),
         arg("--apply", action="store_true"), arg("--force", action="store_true",
                                                      help="unlink rather than quarantine"))
def cmd_keys_gc(args, k):
    from holon.integrity import keys
    p = keys.plan(k, keep=args.keep)
    if not args.apply:
        _out(args, p, f"{len(p['keys'])} key files, {len(p['orphans'])} orphans, {len(p['kept'])} kept "
                      f"(dry run; --apply collects the orphans)")
        return
    out = keys.apply(k, p, force=args.force)
    _out(args, out, f"collected {len(out['removed'])} orphan key file(s) "
                    f"({out['quarantine'] or 'unlinked'}), kept {len(out['kept'])}")


@command("incident waive", "chair", "record why a closed incident's fix carries no guard (a deliberate "
         "decision, not an omission; `holon doctor` checks for it)", arg("work_id"),
         arg("--note", required=True, help="why this fix needs no re-check"))
def cmd_incident_waive(args, k):
    k.auth._put(f"incident:{args.work_id}:waived", args.note[:400])
    _out(args, {"work": args.work_id, "waived": args.note[:400]},
         f"waived: {args.note[:80]}")


@command("guards", "chair", "the registered incident guards (K-2): what re-checks a fixed defect on "
         "every heartbeat, and the incident each came from", mutates=False)
def cmd_guards(args, k):
    # `check` is a reserved word in SQLite, so the column must be quoted: unquoted, the query
    # dies at parse time with `sqlite3.OperationalError: near "check"` and the command reports
    # nothing at all — the one surface that names what re-checks each fixed defect. Measured
    # 2026-10-29 on the live instance, `holon guards` tracebacked on this line for every caller.
    rows = [dict(r) for r in k.wconn.execute(
        "SELECT g.work_id, g.name, g.`check`, g.timeout, g.created_at, t.title AS incident"
        " FROM guards g LEFT JOIN tasks t ON t.id = g.work_id ORDER BY g.created_at")]
    _out(args, rows, "\n".join(f"{r['name']:<30} {r['check']}  ← {r['incident']}" for r in rows)
         or "no guards registered: an incident fix's `guard` field registers one")


@command("audit walk", "any", "walk the audit trail's hash chain and report EVERY break, not "
         "just the first: which event, why it fails, and whether the tail was rewritten (G2)",
         mutates=False)
def cmd_audit_walk(args, k):
    from holon.core.db import walk_chain
    w = walk_chain(k.wconn, stop_at_first=False)
    lines = []
    for b in w["breaks"]:
        lines.append(f"seq {b['seq']:<8} {b['reason']:<10} {b['entity']}:{b['entity_id']}  "
                     f"{b['ts']}  by {b['actor']}" + (f"  — {b['note']}" if b["note"] else ""))
        # G2.1's own second draft: the walk named the break and not what it stepped over. Measured
        # 2026-10-31 on the live instance, the report said "1 separate events were edited or
        # removed" for a `re-linked` row whose predecessor was five rows back — so the operator
        # was told one event moved when three had been abandoned and nothing extended them. The
        # attestation names the second number, so it is printed.
        for s in b["skipped"]:
            lines.append(f"  ↳ skipped seq {s['seq']:<5} {s['entity']}:{s['entity_id']}  "
                         f"{s['ts']}  by {s['actor']}"
                         + (f"  — {s['note']}" if s["note"] else "  — (no note)"))
    for a in w["attestations"]:
        # An attestation does NOT heal the break, and it must not read as if it did. The Chair who
        # accepted the rows after the break is printed after the breaks, so the next reader sees
        # both facts in one walk: the chain is still broken, and a person took responsibility.
        lines.append(f"attested   seq {a['seq']:<8} by {a['actor']}  {a['ts']}  "
                     f"— the Chair accepted the break at seq {a['break_seq']}"
                     + (f": {a['note'][:120]}" if a["note"] else ""))
    if not lines:
        text = f"the chain holds: {w['checked']} events verified, no break"
    else:
        stepped = sum(len(b["skipped"]) for b in w["breaks"])
        # The shape is read from the rows, never from the count: two edits far apart are two
        # edits, and an operator reading "a single event was edited" beside two named seqs would
        # conclude one of them did not happen.
        if w["tail_rewritten"]:
            shape = ("the tail was REWRITTEN: every event from the first break onward also fails, "
                     "so nothing after it can be trusted")
        elif w["one_edited_row"]:
            shape = "a single event was edited, and every event after it still verifies"
        else:
            # The count an operator acts on includes what the chain stepped over: a fork that
            # abandoned three events is not "one separate event was edited or removed".
            shape = ("the rows between and after each break still verify; a skipped row is one "
                     "nothing extends" if stepped else
                     "the rows between and after the breaks still verify")
        text = (f"{w['checked']} events, {w['break_count']} break(s), {stepped} skipped "
                f"event(s): {shape}\n"
                + "\n".join(lines)
                + f"\nlast event that verifies: {w['last_ok_seq']}")
    _out(args, w, text)


@command("audit attest", "chair", "sign, with the Chair key, that the chain's break at seq N has "
         "been seen and the rows that follow are accepted (G2): the honest act for a chain that "
         "cannot be healed, recorded as a hash-chained event so it cannot be denied later",
         arg("--note", help="the Chair's own words, carried on the attestation event"))
def cmd_audit_attest(args, k):
    # `holon audit walk` names every break and what it stepped over; the number that is signed is
    # the one it reports, read here inside the capability rather than passed in — a count a caller
    # supplies is a count that can contradict the rows (G2.1's own defect, one write deeper).
    res = k.audit.attest(note=args.note)
    text = (f"attested the break at event {res['break_seq']} ({res['reason']}) as event "
            f"{res['seq']}, under the Chair key")
    if res["skipped_count"]:
        text += (f"; {res['skipped_count']} event(s) were skipped and are recorded as abandoned: "
                 + ", ".join(str(s["seq"]) for s in res["skipped"]))
    text += ("\nthe chain is not healed — it is attested: every event after the break still "
             "verifies, and `holon audit walk` will keep reporting the break, now beside this "
             "attestation")
    _out(args, res, text)


@command("audit truncate", "chair", "withdraw the events past a break the Chair cannot accept "
         "(the destructive half of G2): refuses without --force, and the refusal is written into "
         "the trail before it is honoured",
         arg("--through", type=int, metavar="SEQ",
             help="the last event to keep (default: the first break's own seq)"),
         arg("--force", action="store_true",
             help="required: the events past the break are deleted from the live chain"),
         arg("--note", help="the Chair's own words, carried on the withdrawal event"))
def cmd_audit_truncate(args, k):
    res = k.audit.truncate(through=args.through, note=args.note, force=args.force)
    _out(args, res, f"withdrew {res['withdrawn']} event(s) past seq {res['through']}"
                    f"\n{res['survive']}"
                    f"\nthe withdrawal is event-{k.audit.last_seq()} on entity 'audit', by the Chair")


@command("cap graph", "any", "the capability graph: every unit, its services, and its consumes/pool edges "
         "(the registry as a graph rather than a directory)",
         arg("--unit", metavar="SLUG", help="only this unit's edges, with its closure and impact"),
         arg("--format", choices=("table", "mermaid", "json"), default="table"), mutates=False)
def cmd_cap_graph(args, k):
    from holon.bylaws import units
    g = units.graph(k)
    if args.unit:
        if args.unit not in g["units"]:
            raise ValueError(f"no unit {args.unit!r} (try `holon cap graph` for the whole set)")
        u = g["units"][args.unit]
        if args.format == "json":         # --format applies to one unit too, not only the whole set
            print(json.dumps({"unit": args.unit, "scope": u["scope"], "version": u["version"],
                              "services": g["services"].get(args.unit, []),
                              "consumes": g["consumes"].get(args.unit, []),
                              "used_by": g["used_by"].get(args.unit, []),
                              "closure": units.closure(k, args.unit, g),
                              "impact": units.impact(k, args.unit, g)}, indent=2, default=str))
            return
        out = {"unit": args.unit, "scope": u["scope"], "version": u["version"],
               "services": g["services"].get(args.unit, []),
               "consumes": g["consumes"].get(args.unit, []),
               "used_by": g["used_by"].get(args.unit, []),
               "closure": units.closure(k, args.unit, g), "impact": units.impact(k, args.unit, g)}
        _out(args, out, _render_unit(args, out))
        return
    if args.format == "json":
        # Print the document, do not route it through `_out` with an empty text: without `--json`
        # as well, `_out` prints the text argument, which is "" -- so `--format json` alone emitted
        # a blank line. The same fix the `--unit` branch already carries.
        print(json.dumps(g, indent=2, default=str, ensure_ascii=False))
        return
    if args.format == "mermaid":
        lines = ["graph LR"]
        for slug, outs in sorted(g["consumes"].items()):
            for o in outs:
                lines.append(f"  {slug} --> {o}")
        for slug, ds in sorted(g["pool"].items()):
            for d in ds:
                lines.append(f"  {slug} -.-> {d}")
        _out(args, {}, "\n".join(lines))
        return
    rows = [(s, g["units"][s]["scope"], g["units"][s]["version"] or "-",
             len(g["services"].get(s, [])), len(g["consumes"].get(s, [])),
             len(g["used_by"].get(s, []))) for s in sorted(g["units"])]
    # The proposals, under the declared set: a draft is a unit that does not exist yet, and
    # printing it as a row would make it read as one. Named, with its service count, so the
    # Chair's queue is visible from the same command that shows the registry.
    draft_lines = [f"  {d['slug']:<16} {'draft':<5} {'':<8} {len(d['services']):>2} svc  (proposed)"
                   for d in g.get("drafts", [])]
    _out(args, {"units": len(rows), "drafts": [d["slug"] for d in g.get("drafts", [])]},
         f"{len(rows)} units\n" + "\n".join(f"  {s:<16} {sc:<5} v{v:<8} {sv:>2} svc  "
                                             f"{c:>2} consumes  {u:>2} used by"
                                             for s, sc, v, sv, c, u in rows)
         + ("\n\nPROPOSED (not in the registry; the Chair promotes them):" if draft_lines else "")
         + ("\n" + "\n".join(draft_lines) if draft_lines else ""))


def _render_unit(args, out: dict) -> str:
    lines = [f"{out['unit']}  scope={out['scope']}  version={out['version'] or 'unversioned'}",
             f"  consumes: {', '.join(out['consumes']) or 'nothing'}",
             f"  used by:  {', '.join(out['used_by']) or 'nobody'}",
             f"  closure:  {' -> '.join(out['closure'])}",
             f"  impact:   {' -> '.join(out['impact'])}"]
    return "\n".join(lines)


@command("cap audit", "any", "the daily infrastructure audit: which bricks were exercised, which look "
         "redundant, which are missing, and which nobody has used -- each with the decision it implies",
         arg("--days", type=int, default=7, help="the window (default 7)"), mutates=False)
def cmd_cap_audit(args, k):
    # `--json` is the global flag now (it is repeatable after the subcommand), so this command no
    # longer declares its own copy — a second one would shadow the global and mean something
    # different depending on where the caller put it.
    from holon.bylaws import units
    a = units.audit(k, args.days)
    if args.json:
        _out(args, a)
        return
    c = a["counts"]
    out = [f"the capability layer over {a['days']} day(s): {c['units']} units,"
           f" {c['exercised']} exercised, {c['redundant']} function collisions,"
           f" {c['missing']} undeclared, {c['stale']} stale"
           + (f", {c['drafts']} proposed" if c['drafts'] else "")
           + (f", {c['unrecorded']} run(s) with NO closure recorded"
              f" (recording began {a['recording_since'][:16]})" if c['unrecorded'] else ""),
           "",
           "EXERCISED (what earned its keep):"]
    out += [f"  {e['unit']:<16} {e['runs']:>3} run(s)  last {e['last'][:16]}"
            for e in a["exercised"][:12]] or ["  nothing ran"]
    out += ["", "REDUNDANT (same function -- read the pairs, then rule):"]
    out += [f"  {r['function']:<12} {', '.join(r['services'])}" for r in a["redundant"][:10]] \
        or ["  no collisions"]
    out += ["", "MISSING (exists and no unit declares it -- adopt or acknowledge):"]
    out += [f"  {m['name']:<28} {m['dept'] or 'org'}" for m in a["missing"][:12]] or ["  none"]
    out += ["", "STATIC INTEGRITY (routes resolve, fences closed, everything declared): holon capability doctor"]
    out += ["", "STALE (no run in the window -- the date is the unit's own last update):"]
    out += [f"  {s['unit']:<16} updated {s['updated_at'][:16]}" for s in a["stale"][:12]] or ["  none"]
    _out(args, a, "\n".join(out))


@command("cap store", "any", "where a capability's data lives (its `store` sibling, beside the brick the "
         "manifest names) -- the one rule that makes a brick relocatable: code in the distribution, "
         "data in the instance",
         arg("unit", metavar="SLUG"), mutates=False)
def cmd_cap_store(args, k):
    from holon.bylaws import units
    p = units.store(k, args.unit)
    _out(args, {"unit": args.unit, "store": str(p)},
         f"{args.unit}'s store: {p}\n"
         "a brick resolves it from the manifest's root, never from its own hard-coded path")


@command("cap fetch", "any", "a capability and everything it depends on: the unit, its services, and its "
         "transitive closure, each with its version and whether it is pooled by a department",
         arg("unit", metavar="SLUG"), mutates=False)
def cmd_cap_fetch(args, k):
    from holon.bylaws import units
    g = units.graph(k)
    if args.unit not in g["units"]:
        raise ValueError(f"no unit {args.unit!r} (try `holon cap graph`)")
    out = []
    for slug in units.closure(k, args.unit, g):
        u = g["units"][slug]
        out.append({"unit": slug, "scope": u["scope"], "version": u["version"],
                    "owner": u["owner"], "updated_at": u["updated_at"],
                    "services": g["services"].get(slug, []),
                    "pooled_by": g["pool"].get(slug, [])})
    _out(args, {"units": out},
         "\n".join(f"{o['unit']:<16} v{o['version'] or '-':<8} {o['owner'] or '-':<16} "
                    f"{len(o['services'])} svc  pooled by {', '.join(o['pooled_by']) or 'nobody'}"
                    for o in out))


@command("cap impact", "any", "what a change to a capability touches: everything that transitively consumes it",
         arg("unit", metavar="SLUG"), mutates=False)
def cmd_cap_impact(args, k):
    from holon.bylaws import units
    g = units.graph(k)
    if args.unit not in g["units"]:
        raise ValueError(f"no unit {args.unit!r} (try `holon cap graph`)")
    hits = units.impact(k, args.unit, g)
    _out(args, {"unit": args.unit, "impact": hits},
         f"{args.unit} is consumed by {len(hits)} unit(s):\n"
         + ("\n".join(f"  {h}  (v{g['units'][h]['version'] or '-'})" for h in hits) or "  nobody"))


@command("bylaws sync", "chair", "regenerate the units tables from $HOLON_HOME/bylaws/units/*.toml "
         "(the only writer; refuses on a manifest that does not parse)")
def cmd_bylaws_sync(args, k):
    from holon.bylaws import units
    out = units.sync(k)
    _out(args, out, f"{out['units']} units, {out['services']} services")


@command("bylaws emit", "chair", "derive bylaws/registry.md from the synced units (U3): the unit tree, "
         "the services each offers, and the consumption graph")
def cmd_bylaws_emit(args, k):
    from holon.bylaws import units
    if not k.wconn.execute("SELECT 1 FROM units LIMIT 1").fetchone():
        raise ValueError("nothing synced yet: `holon bylaws sync` first")
    p = units.emit(k)
    _out(args, {"path": str(p)}, f"registry written to {p}")


@command("bylaws draft", "employee", "propose a unit manifest from a capability your department keeps "
         "running ad hoc (A10): it lands in bylaws/drafts/ and changes nothing until the Chair promotes it",
         arg("slug"), arg("--charter", required=True), arg("--service", required=True),
         arg("--command", required=True, shell=True), arg("--accepts"), arg("--returns"), arg("--note"),
         arg("--args"), arg("--health", shell=True), arg("--pool-of", action="append", default=[]),
         arg("--owner"))
def cmd_bylaws_draft(args, k):
    """The pooling workflow's proposal half: an employee names a script their department keeps
    running and what it is for; the manifest lands in the drafts area, seeding nothing."""
    from holon.bylaws import units
    p = units.draft(k, args.slug, args.charter, args.service, args.command,
                    accepts=args.accepts or "", returns=args.returns or "", note=args.note or "",
                    health=args.health or "", pool_of=args.pool_of, owner=args.owner or "",
                    args=getattr(args, "args", "") or "")
    _out(args, {"draft": str(p)},
         f"drafted {args.slug} -> {p}\n  it seeds nothing; the Chair promotes it: "
         f"holon bylaws promote {args.slug}")


@command("bylaws promote", "chair", "move a draft unit into bylaws/units/ after validation (A10): "
         "the ruling that makes a proposed capability part of the organization",
         arg("slug"))
def cmd_bylaws_promote(args, k):
    from holon.bylaws import units
    p = units.promote(k, args.slug, args.principal.actor)
    _out(args, {"unit": str(p)}, f"promoted {args.slug} -> {p}\n  `holon bylaws sync` to load it")


@command("capability list", "any", "search the capability registry: every route this organization "
         "owns, by kind, function, utility, owner, unit or free text. The dimension an agentic "
         "loop sorts on (holon capability list --function publish --utility core)",
         arg("--kind"), arg("--function"), arg("--utility"), arg("--unit"), arg("--owner"),
         arg("--effect"), arg("--dept"), arg("--text"), arg("--sort", default="function"),
         mutates=False)
def cmd_capability_list(args, k):
    """The registry, queryable. Before this command the only ways to ask "what can I use to X?"
    were to read bylaws/registry.md as prose or to query the SQL views by hand — so an agent
    had to know the registry existed, and a human had to read every note to sort anything."""
    from holon.bylaws import units
    rows = units.query(k, kind=args.kind, function=args.function, utility=args.utility,
                       unit=args.unit, owner=args.owner, effect=args.effect, dept=args.dept,
                       text=args.text, sort=args.sort)
    if args.json:
        _out(args, rows)
        return
    if not rows:
        print("no capability matches that filter")
        return
    print(f"{'UNIT':<14} {'SERVICE':<26} {'KIND':<11} {'FUNCTION':<14} {'UTILITY':<11} COMMAND")
    for r in rows:
        print(f"{r['unit']:<14} {r['service']:<26} {(r['kind'] or '-'):<11} "
              f"{(r['function'] or '-'):<14} {(r['utility'] or '-'):<11} {r['command']}")
    print(f"\n{len(rows)} capability(ies). `holon capability show <unit>:<service>` for one in full.")
    # AND WHAT THE FILTER DOES NOT REACH. An exact filter on `function` omits every capability
    # that declares no function at all, so a reader who asks "which capabilities publish?"
    # and gets two rows cannot tell "two capabilities publish" from "two capabilities say so".
    # Measured 2026-11-12: 38 declared capabilities, the taxonomy carried by the six manifests
    # this build authored and by nothing else — so every function query returned a partial
    # answer that looked complete. The absence is now stated, once, on the listing.
    total, unfilled = k.wconn.execute(
        "SELECT COUNT(*), SUM(CASE WHEN coalesce(kind,'')='' OR coalesce(function,'')='' "
        " OR coalesce(utility,'')='' THEN 1 ELSE 0 END) FROM unit_services").fetchone()
    if unfilled:
        print(f"{unfilled} of {total} declared capabilities declare no taxonomy "
              f"(kind/function/utility), so no filter on those fields reaches them: "
              f"the sortable set is {total - unfilled}, not {total}.")


@command("capability show", "any", "one capability in full: its route, its contract, its taxonomy, "
         "and the note that says which to prefer", arg("id"), mutates=False)
def cmd_capability_show(args, k):
    from holon.bylaws import units
    r = units.one(k, args.id)
    if r is None:
        raise ValueError(f"no such capability: {args.id!r} (holon capability list to see them)")
    if args.json:
        _out(args, r)
        return
    for key in ("unit", "service", "kind", "function", "utility", "architecture", "command", "args",
                "accepts", "returns", "effect", "output", "note", "health", "owner", "pooled_to",
                "charter", "roots"):
        v = r.get(key)
        if v in (None, "", [], ()):
            continue
        if isinstance(v, list):
            v = ", ".join(str(x) for x in v)
        print(f"{key}: {v}")


@command("cap integrity", "any", "the AD/RG coupling: every decision and regression record resolved to the "
         "check that falsifies it. Reports HOLDS / VIOLATED / UNBOUND / DRIFTED / PROSE / UNDECLARED, "
         "and the one number that matters -- how many records the system actually enforces",
         arg("--unit", help="scope to one capability's records"), mutates=False)
def cmd_cap_integrity(args, k):
    from holon.integrity import integrity, rules
    results = integrity.run(k, unit=getattr(args, "unit", None))
    rows = [{"id": r.record.id, "kind": r.record.kind, "state": r.state,
             "check": r.record.check, "violations": r.violations, "detail": r.detail}
            for r in results]
    s = integrity.summarise(rows)
    # The unparsed files belong in THIS count too, not only in `capability doctor`'s. They were
    # collected in `rules.UNPARSED` and printed by the doctor alone, so the two commands disagreed
    # about the corpus's size on the same tree -- which is the defect this layer exists to remove,
    # one level down. A file that tried to be a record and did not parse is part of the denominator.
    unparsed = list(rules.UNPARSED)
    # **A `--unit` RUN ANSWERS FOR THAT UNIT, INCLUDING ITS UNPARSED FILES.** `records()` walks the
    # whole tree and `UNPARSED` is module state, so the list arrives instance-wide: measured 2026-11-15,
    # `cap integrity --unit crm` printed another unit's broken file and exited 1 for a unit whose own
    # corpus was clean. Filter the list to the unit's own tree, which is the question the caller asked.
    _unit = getattr(args, "unit", None)
    if _unit:
        # **A NAMED UNIT THAT DOES NOT EXIST IS AN ERROR, NOT AN EMPTY CORPUS.** Measured 2026-11-15:
        # `--unit nosuchunit` printed "0 records ... ENFORCED: 0 of 0" and exited 0, while
        # `capability show` raises `no such capability: …` for the same slug. A false green on a named
        # unit is worse than a refusal, and two answers to one bad slug is the defect.
        _row = k.wconn.execute("SELECT roots FROM units WHERE slug=?", (_unit,)).fetchone()
        if not _row:
            # A LOOKUP FAILURE, NOT A NEW EXIT PATH. This raised `SystemExit(string)`, and the broker
            # maps a non-int code to 2 -- "the invocation was wrong, nothing ran" -- for a slug that
            # is merely absent, so an agent branching on the code was told to fix its argv when the
            # unit was the problem. `NotFound` is what `main()` already answers as exit 1 with a
            # JSON body, and it is the class the SERVICE layer raises for every other miss ("no
            # task", "no run", "no department"), so the envelope holds, the code stops lying, and
            # the class stops differing. Measured 2026-11-16 through the broker's own mapping:
            # code 2 and 0 bytes on stdout under `--json`.
            from holon.execution.work import NotFound
            raise NotFound(f"no such unit {_unit!r} (try `holon cap graph`)")
        unparsed = [p for p in unparsed if f"/capabilities/{_unit}/" in p.replace(os.sep, "/")]
        # A unit whose records live OUTSIDE `<home>/capabilities/<slug>/` has no corpus here at all --
        # `records()` walks `capabilities/` only. The live instance has one: `oss-growth`, rooted at
        # `/home/ishanp/Documents/github/my-projects/oss-growth`. Say so rather than reporting a clean
        # empty one, which is the "no data" vs "no store" lie the extstore fix removed.
        if not rows and not unparsed and _row[0] and "/capabilities/" not in _row[0]:
            raise NotFound(
                f"unit {_unit!r} keeps its records outside capabilities/ ({_row[0][:60]}...); the "
                "AD/RG corpus is scanned under <home>/capabilities only, so there is nothing to "
                "enforce for it here")
    bad = any(r["state"] in ("VIOLATED", "UNBOUND") for r in rows) or bool(unparsed)
    _ruleless = rules.undeclared_rules()
    if args.json:
        _out(args, {"summary": s, "results": rows, "unparsed": unparsed,
                    "rules_without_a_declared_record": _ruleless})
        return 1 if bad else 0
    for st in ("VIOLATED", "UNBOUND", "DRIFTED", "UNDECLARED", "PROSE", "HOLDS"):
        group = [r for r in rows if r["state"] == st]
        if not group:
            continue
        print(f"\n{st} ({len(group)}):")
        for r in group:
            print(f"  {r['id']:<14} {r['check'] or '-'}")
            for v in r["violations"][:3]:
                print(f"      - {v}")
            if r["detail"]:
                print(f"      {r['detail']}")
    st = s["states"]
    print(f"\n{s['total']} records \u00b7 {st.get('HOLDS',0)} holding \u00b7 {st.get('VIOLATED',0)} violated "
          f"\u00b7 {st.get('UNBOUND',0)} unbound \u00b7 {st.get('DRIFTED',0)} drifted "
          f"\u00b7 {st.get('PROSE',0)} prose \u00b7 {st.get('UNDECLARED',0)} undeclared"
          + (f" \u00b7 {len(unparsed)} unparsed" if unparsed else ""))
    for f in unparsed:
        print(f"  unparsed: {f}")
    if _ruleless:
        # Reported, not gated. A rule that names no record has no claim to contradict, so
        # `_run_one`'s DRIFTED check cannot apply to it -- but the corpus's bookkeeping should still
        # say which rules are unaccounted for, the same way it says which records are unbound.
        print(f"\nRULES WITH NO DECLARED RECORD ({len(_ruleless)}):")
        for rid in _ruleless:
            print(f"  {rid}")
    print(f"ENFORCED: {s['enforced']} of {s['total']} (the corpus's real size)")
    # RETURN the code, do not raise it. `main()` is a function the broker calls (`isolation.py:122`
    # reads its return value), so a command that exits by raising answers a different contract from
    # the other 156: the caller that uses `main()` as a function gets an exception where the exit
    # contract promises an int. The broker happened to convert it correctly, and the one-fence guard
    # could not see this command at all -- it reads `SystemExit` as "argparse refused the argv".
    return 1 if bad else 0


@command("capability doctor", "any", "the capability layer's integrity check: every declared route "
         "that resolves, every pooled unit with a closed fence, and every first-party capability "
         "that nothing declares (the same finding lint reports, as a command a fleet can run)",
         mutates=False)
def cmd_capability_doctor(args, k):
    from holon.bylaws import units
    out = units.doctor(k)
    # **THE COUPLING IS COMPUTED BEFORE EITHER ARM PRINTS.** The `--json` arm used to `_out()` and
    # `raise` on `out["problems"]` alone, which meant (a) a fleet running `--json` got exit 1 for the
    # 26-item backlog the text arm deliberately does not gate on, and (b) the JSON never carried the
    # AD/RG verdict at all -- VIOLATED, UNBOUND and a broken rule module were invisible to the only
    # consumers that parse. Two dispatch arms with different gate semantics for one command is the
    # same defect as a verdict that does not reach the exit code, one level down.
    from holon.integrity import integrity as _ig
    from holon.integrity import rules as _rules
    coupling: dict = {"available": False}
    _coupling_bad = 0
    try:
        _rs = _ig.run(k, load_units=True)
        _s = _ig.summarise([{"state": r.state} for r in _rs])
        # The gate's own contract, the same one `cap integrity` uses: VIOLATED and UNBOUND are a
        # promise the system cannot keep. DRIFTED warns -- a check proving the wrong thing is a
        # defect, but not a broken build -- and it is printed, not swallowed. The doctor used to
        # raise on VIOLATED alone, so a record naming a rule no module registers (or a rule module
        # that failed to import) read as a clean layer on the daily tick: measured 2026-11-15, exit 0
        # with two UNBOUND records and a non-empty LOAD_ERRORS.
        _coupling_bad = (_s["states"].get("VIOLATED", 0) + _s["states"].get("UNBOUND", 0)
                         + len(_rules.UNPARSED))
        coupling = {"available": True, **_s, "unbound": _s["states"].get("UNBOUND", 0),
                    "drifted": _s["states"].get("DRIFTED", 0),
                    "load_errors": dict(_ig.LOAD_ERRORS), "unparsed": list(_rules.UNPARSED)}
    except Exception as e:
        # A coupling that cannot run is a problem, not an absence: report it as one.
        coupling = {"available": False,
                    "error": f"{type(e).__name__}: {e}"}
        out["problems"].append({"kind": "coupling.unavailable", "where": "holon cap integrity",
                                "message": f"the AD/RG coupling could not run: {e}"})
        _coupling_bad = 1
    # **ONE SPLIT, READ BY BOTH ARMS.** This was computed twice -- once inside the JSON branch and
    # again for the text branch -- from the same list by the same rule. Two copies of one predicate
    # is one copy that can be corrected and one that cannot, and the JSON arm's copy was the one
    # nothing printed: a reader comparing the exit code with the text output would be comparing two
    # computations. The comments below explain the split once, for both.
    #
    # Split the problems into BROKEN (a declared route that cannot run, a coupling that cannot load)
    # and BACKLOG (work to do: executables nobody declared, fences nobody closed). The gate fails on
    # the first and counts the second, because a daily page spent on a to-do list is a page the
    # operator stops reading. The backlog is printed either way -- it is still work, and it still has
    # an owner; it just does not wake anyone at 06:00.
    _broken = [p for p in out["problems"] if p["kind"] not in _DOCTOR_BACKLOG]
    if args.json:
        out = {**out, "coupling": coupling}
        _out(args, out)
        return 1 if (_broken or _coupling_bad) else 0
    # The two health views answer different questions and neither is complete alone: this one is
    # STATIC integrity (does every route resolve, is every fence closed, is everything declared),
    # and it is a pass/fail a fleet can run on every tick. `cap audit` is the OPERATIONAL view --
    # what ran, what is redundant, what nobody used, and whether the recording itself has a gap --
    # and it is a ranked report a human reads. Naming the seam is the integration; merging two
    # different shapes would cost the fleet its gate.
    print("not answered here (the operational questions): holon cap audit --days 7")
    #
    # **EACH PROBLEM IS PRINTED ONCE.** The text arm used to loop over `out["problems"]` and then loop
    # over `_broken` again, so every broken problem appeared twice -- measured on a scratch home with
    # one dead route, `bylaws.command` printed two identical lines. A list that repeats its most important
    # row trains the reader to skim it, which is the opposite of what a gate's output is for.
    _backlog = [p for p in out["problems"] if p["kind"] in _DOCTOR_BACKLOG]
    for p in _broken:
        print(f"  {p['kind']:<14} {p['where']:<34} {p['message']}")
    for p in _backlog:
        print(f"  {p['kind']:<14} {p['where']:<34} {p['message']}")
    if _backlog:
        from collections import Counter as _C
        print(f"  backlog ({len(_backlog)}, not gating): "
              + ", ".join(f"{k} x{v}" for k, v in sorted(_C(p['kind'] for p in _backlog).items())))
    # The AD/RG coupling is static integrity too -- does every recorded rule still have its check --
    # so the doctor carries its count AND its verdict. The full per-record report is `cap integrity`;
    # one line here keeps the per-tick gate honest about how much of the corpus is actually enforced.
    if coupling["available"]:
        _cs = coupling.get("states", {})
        print(f"AD/RG coupling: {coupling['enforced']} of {coupling['total']} records enforced "
              f"({_cs.get('VIOLATED', 0)} violated, {coupling['unbound']} unbound, "
              f"{coupling['drifted']} drifted, {_cs.get('UNDECLARED', 0)} undeclared, "
              f"{len(coupling['unparsed'])} unparsed) \u2014 holon cap integrity")
        for cap, err in sorted(coupling["load_errors"].items()):
            print(f"  coupling.load    {cap:<34} the rule module failed to import: {err}")
    else:
        # A coupling that cannot run is a problem, not an absence: say so in the verdict's own voice.
        print(f"AD/RG coupling: UNAVAILABLE ({coupling['error']}) \u2014 holon cap integrity")
    # VIOLATED is a recorded invariant the live store breaks; UNBOUND is a record naming a rule
    # nothing registers, or a rule module that will not load; an unparsed record file is the corpus's
    # own count being wrong. All three are "the layer cannot keep a promise it says it keeps". A
    # DRIFTED record is a check proving the wrong thing, which is a defect to fix, not a build break.
    return 1 if (_broken or _coupling_bad) else 0


# What the doctor GATES on versus what it REPORTS. A gate that fails for a backlog is a gate nobody
# reads: measured 2026-11-14, the doctor exited 1 with 27 problems of which only 1 was broken now
# (a dead route) and 26 were work to do (18 undeclared, 8 open fences). It is the daily gate, and the
# healing config opens an incident at 3 consecutive schedule failures -- so it would have paged the
# operator every three days for a backlog, until the backlog cleared. A page means "something is
# broken", and spending it on a to-do list is how an operator learns to ignore pages.
_DOCTOR_BACKLOG = {"capability.undeclared", "bylaws.fence"}


@command("restore", "chair", "restore a backup into this instance (verifies its checksums first)", arg("path", path=True),
         arg("--force", action="store_true", help="required: the instance's current state is replaced"),
         arg("--verify-only", action="store_true"))
def cmd_restore(args, k):
    from holon.integrity import backup
    if args.verify_only:
        r = backup.verify(args.path)
        _out(args, r, "backup intact" if not r["corrupt"] else f"CORRUPT: {r['corrupt']}")
        return 1 if r["corrupt"] else 0
    if not args.force:
        raise ValueError("restore replaces this instance's state; pass --force (take a backup first)")
    out = backup.restore(k, args.path)
    # The manifest records whether every tree was carried. A restore of a backup that COULD
    # NOT carry one is a success for what it did and a warning about what it did not: the tree
    # that failed keeps its live copy, and the instance is a mix of two timelines unless the
    # operator is told which one it is not holding.
    if out.get("partial"):
        names = "; ".join(f"{f['tree']} ({f['error'][:60]})" for f in out["failures"])
        _out(args, out, f"restored from {out['restored_from']} -- PARTIAL: the backup could not "
                        f"carry {names}, so that tree kept its live copy and is NOT from this "
                        f"backup. Run `holon doctor`")
    else:
        _out(args, out, f"restored from {out['restored_from']}; run `holon doctor`")


@command("adapter test", "chair", "run the harness conformance suite against a driver, or the "
         "supervisor conformance suite against a supervisor command (CONTRACT §12)",
         arg("driver", nargs="?", help="a driver name — omit with --supervisor"),
         arg("--workdir", path=True, help="scratch directory (default: a temporary one)"),
         arg("--clauses", help="comma list of clauses to run (default: all)"),
         arg("--timeout", type=float, metavar="S",
             help="the whole run's budget in seconds (default: 3600); clauses past it report "
                  "out of time rather than a broken harness"),
         arg("--supervisor", metavar="CMD", shell=True, help="test this supervisor command: it reads the prepared "
             "run JSON on stdin, runs the body, renews the lease, enforces the timeout, and hands the "
             "body in (`holon adapter test --supervisor '…'` — the scripted fixture spends no model calls)"))
def cmd_adapter_test(args, k):
    if args.supervisor:
        from holon.integrity import supervisor_conformance
        report = supervisor_conformance.run_supervisor(
            k, args.supervisor, args.clauses.split(",") if args.clauses else None,
            timeout_s=getattr(args, "timeout", None))
    else:
        if not args.driver:
            raise UsageError("a driver name, or --supervisor <cmd>")
        from holon.integrity import conformance
        report = conformance.run(k, args.driver, args.workdir,
                                args.clauses.split(",") if args.clauses else None,
                                timeout_s=getattr(args, "timeout", None))
    _out(args, report, "\n".join(f"{'pass' if c['ok'] else 'FAIL'}  {c['clause']:<22} {c['detail']}"
                                 for c in report["clauses"]) + f"\n{report['passed']}/{len(report['clauses'])} passed")
    return 0 if report["passed"] == len(report["clauses"]) else 1


@command("broker", "kernel", "serve the organization to agents running as [isolation] agent_user (a user service)",
         mutates=False)
def cmd_broker(args, k):
    import pwd
    from holon.execution import isolation
    iso = k.isolation
    if not iso:
        raise ValueError("[isolation] agent_user is not set: agents run as this user and need no broker")
    allowed = {pwd.getpwnam(iso["agent_user"]).pw_uid, os.getuid()}
    home = str(k.home.root)
    k.close()
    print(f"holon broker on {iso['broker']} for uids {sorted(allowed)}", flush=True)
    isolation.serve_broker(home, iso["broker"], allowed)


@command("isolation plan", "chair", "the one-time setup that runs agents as [isolation] agent_user: a script for "
         "root and the ACLs this user applies", arg("--write", metavar="FILE", path=True, help="write the root script here"),
         mutates=True)
def cmd_isolation_plan(args, k):
    from holon.execution import isolation
    plan = isolation.setup_plan(k)
    # `--write` names a path for review; the default is the durable one inside the instance, so
    # the sequence's step 1 and the file it names survive a reboot and the tmpfiles sweep. A
    # deterministic plan's output is a cache, not a deliverable: writing it on every run means
    # regenerating it is just running the command again (2026-10-25: the docs named /tmp, and the
    # Chair's live `sudo sh` found no file — nothing re-created it, because nothing owned it).
    target = Path(args.write) if args.write else Path(plan["setup_script"])
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(plan["root_script"])
    # The plan is reachable from a cold start: with no agent user named it proposes one (the
    # name the root script creates), and the operator's step is to write it into holon.toml
    # rather than to guess it before the plan can be produced at all.
    first = (f"1. as root, once: sudo sh {target}   (written here; `holon isolation plan` regenerates it)\n" if args.write else
             # WITHOUT `--write` the script is the plan's own step 1 and must be labelled as one.
             # Measured 2026-10-23 on the live instance: the raw script was printed and the
             # numbered list then began at "1.5.", so an operator counting along had no step 1
             # — the 46-line shell they were told to read was the one step with no label. The
             # numbering is the whole document; a headless step is where a reader skims.
             f"1. as root, once: review this script and run it with sudo (also written to {target}; `holon isolation plan` regenerates it)\n{plan['root_script']}\n")
    steps = [first]
    if plan.get("proposed"):
        steps.append(f"1.5. done for you: the script above records {plan['agent_user']} in "
                     f"{k.home.root / 'isolation' / 'agent-user'}, which the kernel reads when "
                     "holon.toml is silent (an [isolation] block you write always wins). "
                     "To see it, or to override it: cat that file\n"
                     f"\x20\x20\x20\x20 [isolation]\n\x20\x20\x20\x20 agent_user = \"{plan['agent_user']}\"\n"
                     f"\x20\x20\x20\x20 runner = \"{plan['runner']}\"\n")
    steps.append(f"2. as you: holon isolation apply --force   ({len(plan['acl'])} setfacl commands)\n"
                 "3. python3 install.py --systemd   (writes holon-broker, now that agent_user is set)\n"
                 f"4. holon doctor: the isolation checks probe what {plan['agent_user']} can reach\n\n"
                 f"writes: {', '.join(plan['writes']) or '-'}\n"
                 f"reads: {', '.join(plan['reads'])}\nruns: {plan['runs']}")
    _out(args, plan, "".join(steps))


@command("isolation apply", "chair", "apply the isolation ACLs (agents reach only their trees, run directories "
         "and binaries; every other entry on the way is denied to them)",
         arg("--force", action="store_true",
             help="confirm the whole-instance ACL rewrite: `holon isolation plan` first, and read it"))
def cmd_isolation_apply(args, k):
    from holon.execution import isolation
    # The one destructive command that had no gate at all (measured 2026-10-23, while deciding
    # what a chat surface may offer): `restore` and `keys gc` require an explicit `--force`, this
    # one rewrote every ACL between the kernel's user and every agent with a bare return-press.
    # `isolation plan` stays ungated on purpose — reading what would happen is how you decide
    # whether to spend the force.
    if not args.force:
        raise ValueError("isolation apply rewrites every ACL on this instance; pass --force "
                         "(read `holon isolation plan` first)")
    plan = isolation.setup_plan(k)
    failed = isolation.apply(plan)
    # THE EXIT CODE ANSWERS "IS THE BOUNDARY RIGHT?", NOT "DID EVERY SETFACL BYTE LAND?".
    #
    # A command that failed because the file is owned by the other user is EXPECTED: a tree the
    # operator owns and the agent writes into holds both, and a recursive setfacl cannot succeed
    # for either of them alone -- each user's pass sets what that user owns, and the two passes
    # together are the boundary. Measured live 2026-11-14: 30 such failures, every apply, and
    # the apply exited 1, so the operator was told the boundary was broken while it was complete.
    # The VERIFICATION is the authority: it reads every granted path back and names the ones the
    # ACL does not actually grant. Those are marked UNGUARDED, and only those fail the command.
    ungranted = [f for f in failed if f.startswith("UNGUARDED: ")]
    refused = [f for f in failed if not f.startswith("UNGUARDED: ")]
    _out(args, {"applied": len(plan["acl"]) - len(refused), "refused_by_another_owner": len(refused),
                "ungranted": ungranted, "root_owned_not_fenced": len(plan.get("root_owned_skipped") or [])},
         f"applied {len(plan['acl']) - len(refused)} of {len(plan['acl'])}"
         + (f"; {len(refused)} command(s) were refused on a path the OTHER user owns "
            f"(each user's pass sets what that user owns; together they are the boundary)"
            if refused else "")
         + "".join(f"\nUNGUARDED {f[len('UNGUARDED: '):]}" for f in ungranted))
    return 1 if ungranted else 0


@command("mcp", "any", "serve the organization as MCP tools over stdio (for MCP-capable harnesses)", mutates=False)
def cmd_mcp(args, k):
    from holon import mcp
    k.close()  # each tool call opens its own kernel, authenticated per call
    mcp.serve()


@command("help", "any", "this command registry (--json: the manifest agents read)", mutates=False)
def cmd_help(args, k):
    # `include_globals`: this is the one surface whose reader is composing a call rather than
    # choosing a command, so it is the one that needs the flags every call takes.
    m = manifest(include_globals=True)
    _out(args, m, "\n".join(f"{c['command']:<22} [{c['actor']:<8}] {c['help']}" for c in m)
                           + "\n\nexit codes:\n"
                           + "\n".join(f"  {c:>2}  {means}" for c, means in EXIT_CODES))


# ── the architecture index (holon/capabilities/ad.py; the Chair's 2026-10-25 red-team ruling) ──

@command("ad index", "chair", "rebuild the architecture index from the corpus (the ledger, the design "
         "records, the decisions): refuses to complete while a ledger row names a test the suite does "
         "not carry", mutates=True)
def cmd_ad_index(args, k):
    from holon.capabilities import ad
    r = ad.build(k)
    _out(args, r, f"indexed {r['findings']} findings, {r['records']} design records, "
                  f"{r['decisions']} decisions, {r['guards']} guards -> {r['db']}")


@command("ad find", "any", "search the organization's findings, decisions and design records by topic",
         arg("query", nargs="+", help="words to search for; quote a phrase"), mutates=False)
def cmd_ad_find(args, k):
    from holon.capabilities import ad
    hits = ad.find(k, " ".join(args.query))
    if not hits:
        # `_out`, not `print`: a caller that asked for `--json` and got this sentence on stdout had
        # to treat a prose line as a failed parse, while every other empty result on this CLI
        # answers `[]`. One shape for "nothing matched", whatever the surface.
        _out(args, hits, "no findings, decisions or records match; `holon ad index` builds the index")
        return
    _out(args, hits, "\n".join(f"- [{h['source']}] {h['text']}" for h in hits))


@command("ad show", "any", "one finding, decision or design record by id",
         arg("id", help="an area (findings), an AD id, or a record's file stem"), mutates=False)
def cmd_ad_show(args, k):
    from holon.capabilities import ad
    r = ad.show(k, args.id)
    if r is None:
        # A MISS IS A FAILURE. This printed to stdout and returned None, which `main` turns into
        # exit 0 — so an agent read a successful lookup of nothing, in `--json` mode too. The
        # resolver's own sibling (`capability show`) raises, and this now matches it.
        raise ValueError(f"nothing carries the id {args.id!r}")
    if r["kind"] == "findings":
        _out(args, r, "\n".join(f"- [{row['area']}] {row['defect'][:400]}" for row in r["rows"]))
    else:
        _out(args, r, f"{r.get('id')}: {r.get('title')} ({r.get('status')})")


# ── knowledge bases (holon/capabilities/kb.py; plan docs/plans/2026-10-19-holon-knowledge-layer.md) ──
@command("kb seed", "chair",
         "create a knowledge base from a blueprint, bound to a department or to the organization",
         arg("blueprint", help="a catalog or built-in blueprint name"), arg("slug"),
         arg("--dept", help="the department slug or id; omit, or `org`, for the organization's own KB "
                            "(readable by every employee, writable by the Chair)"))
def cmd_kb_seed(args, k):
    from holon.capabilities import kb
    r = kb.seed(k, args.principal, args.blueprint, args.slug, args.dept)
    bound = f"dept {r['dept']}" if r["dept"] else "the organization (every employee reads, only you write)"
    _out(args, r, f"seeded kb/{r['slug']} from {r['blueprint']}, bound to {bound} ({r['commit']})")


@command("kb list", "any", "the knowledge bases you can see", mutates=False)
def cmd_kb_list(args, k):
    from holon.capabilities import kb
    rows = kb.listing(k, args.principal)
    _out(args, rows, "\n".join(f"{s:<24} dept {e['dept']:<14} {e['blueprint']}" for s, e in sorted(rows.items()))
         or "no knowledge bases")


@command("kb run", "any", "one genome verb in a knowledge base: kb run SLUG VERB [ARGS...]",
         arg("slug"), arg("verb", help="find, view, ask, wake, show, lint, new, move, set or link"),
         arg("tokens", nargs=argparse.REMAINDER, help="the verb's own arguments"))
def cmd_kb_run(args, k):
    from holon.capabilities import kb
    # The verb's text is the deliverable, so it is the TEXT rendering of the row — but it goes
    # through `_out`, so `--json` gives a caller a field it can parse instead of raw prose on
    # stdout (which is what `print(..., end="")` did, in both modes).
    text = kb.run(k, args.principal, args.slug, args.verb, args.tokens)
    _out(args, {"text": text}, text)


@command("kb blueprint draft", "employee", "draft a blueprint from a base; it seeds nothing until the Chair promotes it",
         arg("name"), arg("--base", required=True, help="the built-in or catalog blueprint to start from"))
def cmd_kb_draft(args, k):
    from holon.capabilities import kb
    r = kb.draft(k, args.principal, args.name, args.base)
    _out(args, r, f"drafted {r['draft']}: {'passes' if r['pass'] else 'fails'} blueprint check ({r['message']})")


@command("kb blueprint check", "employee", "genome blueprint check on a draft or a catalog blueprint",
         arg("name"), mutates=False)
def cmd_kb_check(args, k):
    from holon.capabilities import kb
    r = kb.check(k, args.principal, args.name)
    _out(args, r, f"{r['blueprint']}: {'passes' if r['pass'] else 'fails'} ({r['message']})")


@command("kb blueprint promote", "chair", "promote a passing draft into the catalog: the Chair's ruling", arg("name"))
def cmd_kb_promote(args, k):
    from holon.capabilities import kb
    r = kb.promote(k, args.principal, args.name)
    _out(args, r, f"promoted {r['promoted']} to the catalog")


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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="holon", description="Holon: an agentic OS that runs as an organization",
                                formatter_class=_DefaultsFormatter)
    p.add_argument("--home", help="instance root (default: $HOLON_HOME)")
    p.add_argument("--token", help="a run token (default: $HOLON_RUN_TOKEN)")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    # The read-only door the distribution's own trust-boundary instruction has named since
    # 2026-10-24. `Kernel(readonly=True)` has existed and been mutation-verified since that
    # audit; what never existed was a way to reach it from the command line, so the
    # instruction "read live state only with `mode=ro`" sent every agent down the write path
    # instead -- which is what a probe of this distribution did to itself.
    p.add_argument("--mode", choices=["ro", "rw"], default="rw",
                   help="`ro`: open the instance's databases read-only (a command that must write is refused by name)")
    p.add_argument("--version", action="version", version=f"holon {__version__}")
    root = p.add_subparsers(dest="cmd", required=True)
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


def main(argv: list[str] | None = None, broker: dict | None = None) -> int:
    """`broker`: set by the broker (isolation.py) for an agent's request: who it is comes only from its
    token or key, only agent commands run, and file arguments come from the request."""
    global _FILES
    from holon.execution.security import AuthError
    argv = _positional_flags(list(argv) if argv is not None else list(sys.argv[1:]))
    args = _parse(argv)
    # The globals are repeatable after the subcommand (`_global_parent`), and they carry
    # `SUPPRESS` so a subparser never resets a flag given before it. The root parser still owns
    # the real defaults, so an absent flag is filled here rather than at each reader.
    for _k, _v in (("home", None), ("token", None), ("json", False), ("mode", "rw")):
        if not hasattr(args, _k):
            setattr(args, _k, _v)
    cmd: Command = args._command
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
        _FILES = broker.get("files") or {}
    # `help` is the registry, not the instance: it answers with no home configured, which is
    # exactly when an agent needs it. Measured: `holon help` with no home and no $HOLON_HOME
    # exited 2 ("HOLON_HOME is not set"), so the one command that describes the surface was
    # unreadable before `holon init` -- and `--home <any dir>` was the undocumented workaround.
    # Nothing else here is special-cased: every other command needs an instance to answer.
    if cmd.path == ("help",):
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
        ro = getattr(args, "mode", "rw") == "ro" or getattr(cmd, "readonly", False)
        if ro and cmd.mutates:
            print(f"holon: `{' '.join(cmd.path)}` writes, so it is refused in read-only mode "
                  "(`--mode ro`); drop the flag to run it", file=sys.stderr)
            return FORBIDDEN
        # THE RECOVERY COMMAND MUST BE ABLE TO OPEN ITS OWN VICTIM. `cmd_migrate` is handed a Kernel
        # like every other verb, and the Kernel's schema gate raises on a database with a pending
        # migration -- so `holon migrate` refused on exactly the state it exists to clear, naming
        # itself in its own refusal, and no test in the suite ran the command to find out.
        # One verb, one flag, and the flag is derived from the command path rather than trustable.
        allow_behind = getattr(cmd, "path", None) == ("migrate",)
        k = Kernel(home, actor="anonymous", readonly=ro, allow_behind=allow_behind)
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
        if args.json:
            print(json.dumps({"error": type(e).__name__, "message": str(e)}))
        else:
            print(f"holon: {type(e).__name__}: {e}", file=sys.stderr)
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
        return 1
    finally:
        _FILES = None
        if k is not None:
            k.close()

"""`holon mcp`: the organization as native tools, over the Model Context Protocol (stdio, JSON-RPC 2.0).

Any MCP-capable harness can mount this server instead of teaching agents shell commands. Each tool
is a command from the CLI registry (holon/cli.py), called in-process with the same authentication:
the server inherits the harness's environment, so `HOLON_RUN_TOKEN` (push mode) or `HOLON_KEY`
(pull mode) identifies the employee, and every call is checked against the command's actor class.
Two tools are MCP-only: `holon_whoami` (who you are, what you are working on) and `holon_submit`,
which takes the result envelope as a structured argument, so observe-stage agents that have no
file-write tool still hand in a typed result instead of printing JSON.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from holon import __version__
from holon.core.env import env_run_token

PROTOCOL = "2025-06-18"

# The agent-facing surface is DERIVED from the registry's own actor class, never hand-listed.
# The actor class is the law (vocab.ACTOR_CLASSES, law 8 in AGENTS.md): a command an employee may
# run with no approval is one an MCP employee may call, and a chair-only or kernel-only command
# is never exposed however useful it looks. A hand-maintained tuple silently drifted from that law
# — 23 `any` commands were unreachable, including `task list`, so a mounted employee could not
# discover the work it was meant to claim (2026-10-21 reachability audit, F1/F8). Deriving the list
# makes that class of omission a test failure instead of a runtime surprise.
AGENT_ACTORS = ("any", "employee")
# The short list of exceptions, each with its reason, because derivation has to stay closed:
#   mcp   — the server itself; exposing it would let a harness spawn a nested server
#   lint  — instance lint is the kernel's self-check on artifacts; an employee runs `doctor`
#   skill check — validates the library, which an employee may read but not author
#   contract schemas — its `--write DIR` publishes the schemas to a directory an agent names, which
#                     is a file write outside the workdir: the actor class is `any`, but the write
#                     reaches where a body must not reach (test_agents_reach_only_agent_commands)
#
# **`help` is NOT on this list, and that is deliberate.** It used to be, on the grounds that
# `mcp.tools()` already publishes every exposed tool's schema. That is true of the MCP door and
# irrelevant to the other one: the broker check in `cli.main` runs BEFORE the `help` special-case,
# so a body reaching the kernel through the broker could not list its own commands at all, and the
# only route left was guessing. Measured 2026-11-16, emulating the broker exactly:
# `holon help` -> rc=4, "not available to agents", while `status` on the same path answered. `help`
# takes no home, writes nothing, and is answered before any kernel is opened, which is the whole
# reason the special-case exists -- so there is nothing for the fence to protect.
AGENT_BLOCKLIST = ("mcp", "lint", "skill check", "contract schemas")
#   contract schemas — its `--write DIR` publishes the schemas to a directory an agent names, which
#                     is a file write outside the workdir: the actor class is `any`, but the write
#                     reaches where a body must not reach (test_agents_reach_only_agent_commands)
# `whoami|submit` and `help` are blocked from the REGISTRY's generic path and published
# separately, so their agent reach is one decision made in one place. `whoami` is a body's
# identity, `submit` how it hands its result in, and `help` the registry of everything else -- it
# takes no home, writes nothing, and `cli.main` answers it before any kernel is opened, which is
# why the special-case exists at all. The previous arrangement had `BROKER_EXTRA` in `cli.py`
# hand the same three back through the other gate, and `MCP_ONLY` describing the intent while no
# code read it, so one registry answered two questions depending on the transport.
AGENT_ALWAYS = ("whoami", "submit", "help")


def _cli_hooks_ready() -> None:
    """Populate the `cli.*` runtime hooks if `holon.cli` was never imported.

    `agent_commands()`/`tools()`/`call()` read hooks that `holon.cli.__init__` registers as an
    import side effect. A process that reaches `holon.mcp` without importing `holon.cli` (the
    MCP stdio server, a test that imports `holon.mcp` directly) would otherwise see an empty
    registry and publish only the two hand-written tools — safe, and useless. Importing the CLI
    package here is idempotent: `holon.cli` only reaches `holon.mcp` lazily. The import targets
    `holon.cli._core`, NOT `holon.cli`: importing the submodule still executes `holon/cli/__init__.py`
    (parent packages always do), so every command module registers and the `cli.*` hooks populate —
    while the AST edge lands on `_core`, which never reaches back to `mcp`. `import holon.cli` here
    closed a runtime import cycle (`cli → _dispatch → integrity → mcp → cli`) that
    `tests.test_import_direction` gates as zero-SCC.
    """
    from holon.core import runtime_hooks
    if runtime_hooks.get("cli.REGISTRY") is None:
        import holon.cli._core  # noqa: F401 — parent __init__ registers cli.REGISTRY / cli._arg_schema


def agent_commands() -> list[tuple[str]]:
    """Every registry command an employee may call, derived from its actor class.

    One derivation, consumed by both gates (the MCP fence and the broker's), so an agent's reach
    does not depend on which transport it arrived on. `AGENT_ALWAYS` names commands the fence
    restores over `AGENT_BLOCKLIST`: reach is decided here and nowhere else."""
    _cli_hooks_ready()
    from holon.core import runtime_hooks
    REGISTRY = runtime_hooks.get("cli.REGISTRY") or []
    always = set(AGENT_ALWAYS)
    return sorted(c.path for c in REGISTRY
                  if c.actor in AGENT_ACTORS
                  and (" ".join(c.path) in always or " ".join(c.path) not in AGENT_BLOCKLIST))


def _tool_name(path: tuple[str, ...]) -> str:
    return "holon_" + "_".join(p.replace("-", "_") for p in path)


# ─── the consolidated family surface ────────────────────────────────────────────────────────
# A family's subcommands share one door, selected by `action`. Publishes one tool per family
# instead of one per subcommand: 49 doors today (27 families + 20 roots + whoami/submit) against
# 97, which is what the consolidation below spends.
#
# Why families are door-legal as one tool: measured 2026-12-03 across all 27 published families,
# no two siblings of one family disagree on an argument's TYPE. The flags are shared by one or two
# families (memory 4, msg 3, skill 3) and they agree wherever they collide, so one schema carries
# the union without telling any caller a lie.
#
# Why the lens exists at all: `tools()` is the surface a body sees the whole run, and 40,512 bytes
# of it is context a researcher will never spend. The lens is FLOOR + ROLE_CORE. FLOOR is a
# CONSERVATIVE POLICY, not a measurement: the words every role's own skill bodies already name,
# measured 2026-12-03 across the seven skill files, are only `claim`, `run` and `skill` (3 of the
# 17 below) — the other fourteen are named by three or fewer of the six roles. The floor keeps all
# of them anyway, so a role that needs a word never silently loses it, at a cost every role pays
# once. That trade is stated here rather than hidden behind a count no one re-reads, because the
# floor is exactly where a reader assumes a measurement lives. ROLE_CORE is declared from each
# role's stage contract — the same derivation `agent_commands()` uses, from the law rather than a
# hand-list, and the reason a role that needs something never silently loses it.
FLOOR_COMMANDS = frozenset({
    "admit", "audit", "board", "brief", "bylaws", "cap", "capability", "claim", "dept",
    "doctor", "emp", "evolve", "graph", "guide", "help", "janitor", "memory", "msg",
    "objective", "operation", "org", "permit", "plan", "plugin", "queues", "run", "scope",
    "skill", "status", "submit", "task", "whoami",
})

# Words every body of the role needs, on top of FLOOR_COMMANDS. Head and steward govern capacity,
# people and the record law; the executor runs; the researcher and verifier read the corpus back;
# the planner reads what already exists so it does not step around it.
# The researcher and the verifier read the corpus back through the SAME two doors, and until
# 2026-12-03 they were two map entries carrying one decision: measured, their surfaces came out
# byte-identical (20 tools, 14,288 bytes each), which is what two copies of one value look like
# before anyone notices. Two entries stay — one certifiable role each — but the value is recorded
# once, with the measurement that proved they are the same surface.
RESEARCHER_CORE = ("kb", "topic")
ROLE_CORE_COMMANDS = {
    "executor": ("automation", "recall", "window"),
    "researcher": RESEARCHER_CORE,
    "planner": ("cap", "playbook"),
    "verifier": RESEARCHER_CORE,
    "head": ("ad", "charter", "law", "playbook", "hr"),
    "steward": ("ad", "charter", "law", "playbook", "hr", "events"),
}

ROLE_COMMANDS = {role: FLOOR_COMMANDS | set(core) for role, core in ROLE_CORE_COMMANDS.items()}


# THE SCHEMA IS BUILT ONCE, IN `cli`, AND READ HERE. This module used to carry its own copy of the
# builder -- two functions with one name and one job, one per transport -- and the two had already
# drifted: `cli` maps `type is float` to `"number"` and this copy had no float branch at all, so it
# fell through to `"string"`. `holon window` is actor `any` with `--hours` typed float and IS in
# `agent_commands()`, so an MCP caller was being told to send text. The copies also disagreed on
# what to hide: `cli` drops `as_` AND `intake_key`, this one dropped only `as_` -- latent today
# (`task add` is actor `intake`, outside `AGENT_ACTORS`) but a second copy is a second place to
# forget it. `cli`'s returns a flat dict, so the tuple form is derived here at the two call sites.
def _arg_schema(a: tuple, kw: dict) -> tuple[str, dict, bool, bool] | None:
    _cli_hooks_ready()
    from holon.core import runtime_hooks
    fn = runtime_hooks.get("cli._arg_schema")
    if fn is None:
        return None
    spec = fn(a, kw)
    if spec is None:
        return None
    return (spec["name"], {"type": spec["kind"],
                           **({"enum": spec["choices"]} if spec["choices"] else {}),
                           **({"description": spec["help"]} if spec["help"] else {})},
            bool(spec["required"]), bool(spec["positional"]))


def _properties_of(stage: str) -> dict:
    """The properties `contract.json_schema(stage)` describes, in the flat form a client needs.

    A stage is either one shape (a plain object of properties) or several (a `oneOf` over its
    variants, each keyed by `kind`). Both are the same contract — the renderer differs, not the
    rules — so both are flattened here: a field any variant declares is published with the type it
    declared. The stage's `kind` discriminator is kept, because a client that cannot type `kind`
    cannot choose a variant."""
    from holon.core import contract
    schema = contract.json_schema(stage)
    props: dict = {}
    for variant in (schema.get("oneOf") or [schema]):
        for name, spec in (variant.get("properties") or {}).items():
            props.setdefault(name, spec)
    return {k: v for k, v in props.items() if k != "kind"} | {"kind": {"type": "string"}}


# The union of every stage's published properties, for a server that cannot tell which stage it is
# serving. A stage-less tool that publishes nothing tells the client nothing, and a client that
# guesses wraps its lists (measured 2026-10-20: a real plan, lost to a shape it never chose).
ALL_STAGE_PROPERTIES: dict[str, dict] | None = None


def _all_properties() -> dict:
    global ALL_STAGE_PROPERTIES
    if ALL_STAGE_PROPERTIES is None:
        from holon.core import vocab
        merged: dict = {}
        for stage in vocab.STAGES:
            try:
                for name, spec in _properties_of(stage).items():
                    merged.setdefault(name, spec)
            except Exception:  # a stage with no schema yet adds nothing; it never erases a type
                continue
        ALL_STAGE_PROPERTIES = merged
    return ALL_STAGE_PROPERTIES


def _result_schema_for_stage(stage: str | None) -> dict:
    """The envelope schema to publish for `stage` (None = the server cannot tell)."""
    props = _properties_of(stage) if stage else _all_properties()
    if not props:
        return {"type": "object", "description": "the result envelope (see the brief's Output section)"}
    which = f"the {stage} result envelope" if stage else "the result envelope"
    return {"type": "object",
            "description": f"{which} (the exact shape the brief describes; lists are arrays)",
            "properties": props}


def _flat_type(spec: dict) -> str:
    """The type a 2-tier field is published as, for a contract field that has no plain `type`.

    `steps` is text-or-list in the contract, so it is a `oneOf` with no `type` of its own. The
    old body read `v.get("type")` on that and published `{"type": "object"}`, which is the shape
    that made a client wrap an array (the defect this whole envelope exists to prevent). `array`
    wins when any variant is an array: a list field must stay the type a client coerces TO.
    """
    if spec.get("type"):
        return str(spec["type"])
    variants = [w for w in (spec.get("oneOf") or []) if isinstance(w, dict)]
    for w in variants:
        if w.get("type") == "array":
            return "array"
    return str(variants[0].get("type", "object")) if variants else "object"


def _envelope_2tier(schema: dict) -> dict:
    """The published envelope: every top-level field, its type and its one-line meaning.

    THE 16 KB CEILING, measured 2026-12-03: `submit`'s `result` is the union of every stage's
    envelope — 45 properties, 8,385 bytes of nested `items`/`oneOf`/`properties`, which is half
    the 19,594 bytes an executor's whole tool list cost. The nested type of a list item is what
    tells a client not to wrap an array, so it cannot simply be deleted.

    It is made 2-tier instead, the same shape W2-1 and W2-2 both prescribe for the CLI and for
    the unit catalog: the published form carries every field a body composing the result needs
    (name, type, what it is for), and the nested shape stays in `contract schemas`, the command
    that already writes the schemas to a directory an agent names. A client deep in a nested
    field asks for it rather than carrying it for its whole run.
    """
    props = schema.get("properties") or {}
    out = {}
    for k, v in props.items():
        e = {"type": _flat_type(v)}
        if e["type"] == "array":
            items = v.get("items") or next((w.get("items") for w in v.get("oneOf") or ()
                                            if isinstance(w, dict) and w.get("items")), None)
            if items:
                e["items"] = {"type": items.get("type", "object")}
        if v.get("description"):
            e["description"] = v["description"]
        out[k] = e
    return {"type": "object",
            "description": (schema.get("description", "") +
                            "; the nested shape of a field is in `holon contract schemas`"
                            ).strip("; "),
            "properties": out}


def _result_schema() -> dict:
    """The envelope schema for THIS run's stage, published to the client.

    **Why (measured 2026-10-20).** A client that cannot type a field coerces an
    untyped array to an object and wraps it as `{"item": [...]}`. A real body produced a
    complete plan; the client transmitted it wrapped; the kernel rejected it and the plan
    was lost. The cause was this tool publishing `result` as a free-form object with no
    `properties` — the client had no field types to coerce *to*, so it guessed.

    The kernel already knows the shape: `contract.json_schema(stage)` is the one writer
    of the rules, and the same schema is rendered beside every brief as
    `envelope.schema.json`. Publishing it here means the tool and the brief agree, and a
    coercing client has the types it needs.

    The stage comes from the run the token belongs to. When it cannot be read — a server started
    by hand, a probe, a harness that mounts the server outside a run — the published schema is the
    union of every stage's, not a free-form object. The tolerance that makes a shape repair safe
    (`contract._repair_untyped_lists`) is a floor, not a reason to leave the client blind.
    """
    return _result_schema_for_stage(_run_stage())


def _run_stage() -> str | None:
    """The stage of the run this server belongs to, from its run token."""
    token = env_run_token()
    if not token:
        return None
    try:
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        home = Home.resolve(Path(os.environ.get("HOLON_HOME", "~/holon")))
        # A scoped run's token lives on its shard's work DB, not holding: without this the
        # stage read fails and the server publishes the unnarrowed tool surface to an
        # observe-stage body (the same shard blindness `HOLON_SCOPE` fixes on the CLI).
        work_db = shard = None
        scope = os.environ.get("HOLON_SCOPE") or ""
        if ":" in scope:
            kind, _, slug = scope.partition(":")
            from holon.core.topology import TopologyPaths
            tp = TopologyPaths(home.root)
            mk = {"venture": tp.venture_db, "service": tp.service_db,
                  "plugin": tp.plugin_db}.get(kind)
            if mk is not None:
                work_db, shard = mk(slug), scope
        # G4, 2026-10-30: this helper only reads one run's stage, and it was opening the
        # kernel read-WRITE as the CHAIR -- the widest principal the distribution has, with
        # the write door open, to answer a question about which stage a token's run is at.
        # A read that opens read-write as chair is the same defect the 2026-10-24 audit row
        # measured on the doctor: an artefact the reader never intended (a `-wal`, migration
        # stamps) plus authority the question never needed. Both narrowed here -- `anonymous`
        # because a run token is not the Chair, and `readonly=True` because nothing writes.
        # `principal(token)` still resolves the token: the principal comes from the token,
        # not from the constructor's actor.
        k = Kernel(home, actor="anonymous", readonly=True,
                   work_db_path=work_db, shard_id=shard)
        try:
            p = k.auth.principal(token)
            run = k.work.get_run(p.run_id) if p.run_id else None
            return (run or {}).get("kind")
        finally:
            k.close()
    except Exception:
        return None


def _stage_posture(stage: str | None) -> str | None:
    """`observe` or `act` for a stage name OR a posture name, from the canonical table.

    `observe` is a posture, not a stage: `vocab.POSTURE` maps research/shape/plan/approve/
    verify/retro/repair -> observe and execute -> act. Measured 2026-12-02, a caller that passed
    `stage="observe"` got `POSTURE["observe"] -> None`, which read as "no filtering" — so the
    one name a reader would most likely type meant no posture filter at all. Both spellings now
    resolve to the same answer, and an unknown name still returns None, the full surface: a typo
    must never silently widen the surface (a misspelled stage would otherwise publish act tools
    under an observe label).

    The posture is not advice to the agent: an observe stage has no file-write or
    mutating tool in its harness fence, so publishing mutating tools to it only
    wastes its context and invites calls the fence then refuses.
    """
    if not stage:
        return None
    from holon.core import vocab
    if stage in ("observe", "act"):
        return stage
    return vocab.POSTURE.get(stage)

def _tier_of(cmd) -> str:
    """The command's surface tier, read through the registry hook (never a second list)."""
    _cli_hooks_ready()
    from holon.core import runtime_hooks
    fn = runtime_hooks.get("cli.tier_of")
    return fn(cmd) if fn else "ops"


def _all_tools() -> bool:
    """`holon mcp --all-tools` publishes the full agent surface; default is `core` tier only."""
    return os.environ.get("HOLON_MCP_ALL_TOOLS") == "1"


def tools(stage: str | None = None, role: str | None = None) -> list[dict]:
    """The published tool surface for this connection.

    `stage` narrows the surface: an `observe` posture sees each family's READ-ONLY
    subcommands, plus `whoami`/`submit`/`help`, because its harness has no write tool and a
    mutating command it cannot complete is pure schema overhead.

    MEASURED 2026-12-02 before this was fixed: the rule dropped a family only when NO subcommand
    was read-only, and every multi-subcommand family on this registry had at least one — 21 of 36 —
    so the filter was a no-op. `stage='observe'` published the same 47 tools and the same 23,584
    bytes as `stage='execute'`, with a mutating action inside every `action` enum an observe body
    read. With no stage (a hand-started server, a probe) the full agent surface is published, which
    is the one answer that cannot hide a tool a caller needs.

    `role` narrows it further, to the surface that role's own skill bodies already name (FLOOR + its
    declared core). A body reads the tool list for its whole run, so a surface that carries the
    keys another role uses is context it cannot spend — 97 tools, 40,512 bytes, for a researcher
    whose 20 tools are 13 KB of it. With no role the full (posture-narrowed) surface is published:
    a probe that names no role gets the one answer that cannot hide a tool it needs.

    A family's subcommands are ONE tool, chosen by `action`. The registry stays the source of
    every path and argument; this is a view, never a second registry.
    """
    _cli_hooks_ready()
    from holon.core import runtime_hooks
    REGISTRY = runtime_hooks.get("cli.REGISTRY") or []
    if stage is None:
        stage = _run_stage()
    posture = _stage_posture(stage)
    observe_only = posture == "observe"
    allowed = ROLE_COMMANDS.get(role) if role else None
    by_path = {" ".join(c.path): c for c in REGISTRY}
    out = [
        {"name": "holon_whoami", "description": "Who you are in the organization and what you are working on now.",
         "mutates": False, "inputSchema": {"type": "object", "properties": {}}},
        {"name": "holon_submit",
         "description": "Hand in this run's result: the JSON envelope the stage brief describes, as an object. "
                        "Use this instead of writing result.json when you have no file-write tool.",
         "mutates": False,
         "inputSchema": {"type": "object", "required": ["result"], "properties": {
              "result": _envelope_2tier(_result_schema()),
              "run_id": {"type": "string", "description": "default: the run your token belongs to"}}}}]
    # `mutates` was absent from these two hand-written entries: the read-only answer worker the
    # telegram adapter holds refuses any tool whose schema does not declare it, so the two doors a
    # body reaches for first were exactly the two it could not use. Measured, not inferred --
    # `tools()` advertises 0 reads without it.
    # `whoami` and `submit` are in that hand-written list *and* in `agent_commands()` (AGENT_ALWAYS
    # restores them over the blocklist, which is how they reach the fence at all), so the loop below
    # would emit each a second time from argparse. A client resolves a tool list by name and a dict
    # keeps the LAST duplicate, so the argparse copy — `run_id` and `file`, no `result` — was what
    # every dict-resolving client was given: a body told to hand in a `result` the schema it
    # validated against never named. The emission is deduped here, at the writer, rather than by
    # removing either command from the fence.
    emitted = {t["name"] for t in out}
    # Sprint 6 surface tiers: the DEFAULT published surface is the `core` tier — the families a
    # body actually reaches for — so a mounted agent's tool list stays small enough to spend.
    # `--all-tools` (`HOLON_MCP_ALL_TOOLS=1`) publishes the full agent surface. This is a VIEW
    # filter on top of the actor-class fence (`agent_commands()`), which still decides reach:
    # `call()` refuses a non-core command the same way it refuses an unlisted one.
    slim = not _all_tools()
    families: dict[str, list] = {}
    for p in agent_commands():
        c = by_path[" ".join(p)]
        if slim and _tier_of(c) != "core":
            continue
        if len(p) >= 2 and " ".join(p) not in emitted and " ".join(p) not in ("whoami", "submit"):
            families.setdefault(p[0], []).append(c)
    for fam, subs in sorted(families.items()):
        if allowed is not None and fam not in allowed:
            continue
        # THE FILTER IS ON EACH FAMILY'S ARTICLES, NOT THE FAMILY. The old rule (`not any(read
        # only sub)`) only dropped a family that was entirely mutating, which on this registry
        # meant none of them. Now the family is published with the subcommands an observe body
        # may call, and dropped only when that leaves nothing at all.
        if observe_only:
            subs = [s for s in subs if not s.mutates]
            if not subs:
                continue
        props, required = {}, []
        for s in subs:
            for a, kw in s.args:
                spec = _arg_schema(a, kw)
                if spec is None:
                    continue
                arg_name, sp, req, positional = spec
                # H-14: the positional marker is part of the tool contract — a runtime building
                # argv from this list must know which properties are positional (native read it).
                if positional:
                    sp["positional"] = True
                props.setdefault(arg_name, sp)
        # `required` is the intersection over the family's subcommands, never the union: `msg ack`
        # needs only {message} while `msg send` needs {to, message, body}, so a union makes a
        # perfectly valid call to the smaller one schema-invalid. Each subcommand's own
        # requirements are one `holon <family> <action> --help` away, which the description names.
        sets = []
        for s in subs:
            need = set()
            for a, kw in s.args:
                spec = _arg_schema(a, kw)
                if spec is not None and spec[2]:
                    need.add(spec[0])
            sets.append(need)
        required = sorted(set.intersection(*sets)) if sets else []
        # The action is the path TAIL, not `path[1]`: a three-level command (`kb blueprint draft`,
        # `kb blueprint promote`) published `path[1]` as its action, so all three collapsed into
        # "blueprint" and the door could not tell them apart — a duplicate enum entry and a
        # subcommand a caller could not reach. The tail keeps one level per command.
        actions = sorted({" ".join(s.path[1:]) for s in subs})
        # Put the family door's `action` discriminator LAST so a subcommand's own argument
        # named `action` (e.g. `evolve crystallize`, `evolve kernel-gate`, `janitor docs`)
        # cannot clobber the door's subcommand enum.
        schema: dict = {"type": "object",
                        "properties": {**props,
                                       "action": {"type": "string",
                                                  "enum": actions}}}
        if required:
            schema["required"] = required
        name = "holon_" + fam.replace("-", "_")
        if name not in emitted:
            emitted.add(name)
            out.append({"name": name, "mutates": any(s.mutates for s in subs),
                         # `mutates` is the read-only door's contract with the telegram answerer: a body
                         # that may read but must not write refuses any tool that does not declare it.
                         # A family door is published per subcommand under observe, so the honest value
                         # is whether ANY reachable subcommand mutates — a door whose enum still holds a
                         # mutating action does not advertise itself as a read.
                         "description": f"{fam}: " + ", ".join(
                            " ".join(s.path[1:]) for s in sorted(subs, key=lambda c: c.path)),
                        "inputSchema": schema})
    for p in agent_commands():
        c = by_path[" ".join(p)]
        if slim and _tier_of(c) != "core":
            continue
        if len(c.path) >= 2 or _tool_name(c.path) in emitted:
            continue          # a family door was just published; `help` stays reachable normally
        if allowed is not None and c.path[0] not in allowed:
            continue
        if observe_only and c.mutates and " ".join(p) not in AGENT_ALWAYS:
            continue
        emitted.add(_tool_name(c.path))
        props, required = {}, []
        for a, kw in c.args:
            spec = _arg_schema(a, kw)
            if spec is None:
                continue
            arg_name, sp, req, positional = spec
            props[arg_name] = sp
            if positional:
                sp["positional"] = True
            if req:
                required.append(arg_name)
        schema: dict = {"type": "object", "properties": props}
        if required:
            schema["required"] = required
        out.append({"name": _tool_name(c.path), "description": c.help,
                    "mutates": c.mutates, "inputSchema": schema})
    return out


def _run_cli(argv: list[str], readonly: bool = False) -> tuple[int, str, str]:
    """Run one command as the kernel.

    `readonly` is the MCP half of the read-only door. It was missing: `cli.main(["--json", *argv])`
    opened `Kernel(readonly=False)`, so every read a mounted employee made went through the WRITE
    door and took the migration path — the one thing `--mode ro` exists to prevent, defeated on the
    transport employees actually use. The direct path already opens `readonly=True` (:183); this is
    the same door for the tool path, and the caller passes it from the command's own class.
    """
    from holon.core import runtime_hooks
    cli_main = runtime_hooks.get("cli.main")
    out, err = io.StringIO(), io.StringIO()
    argv = ["--json", *(["--mode", "ro"] if readonly else []), *argv]
    with redirect_stdout(out), redirect_stderr(err):
        try:
            if cli_main is None:
                return 2, "", "holon mcp: CLI dispatcher is not registered"
            rc = cli_main(argv)
        except SystemExit as e:  # argparse usage errors
            rc = e.code if isinstance(e.code, int) else 2
    return rc, out.getvalue(), err.getvalue()


def call(name: str, arguments: dict) -> tuple[bool, str]:
    """Run one tool; returns (is_error, text)."""
    _cli_hooks_ready()
    from holon.core import runtime_hooks
    REGISTRY = runtime_hooks.get("cli.REGISTRY") or []
    if name == "holon_whoami":
        rc, out, err = _run_cli(["whoami"])
        if rc != 0:
            return True, err.strip()
        info = json.loads(out)
        if info["principal"] != "employee":
            return False, json.dumps({"principal": info["principal"], "note": "not an employee session"})
        rc, card, err = _run_cli(["emp", "card", info["employee_id"]])
        info["identity"] = json.loads(card).get("markdown") if rc == 0 else err.strip()
        return False, json.dumps(info, indent=2)
    if name == "holon_submit":
        run_id = arguments.get("run_id")
        if not run_id:
            rc, out, _ = _run_cli(["whoami"])
            run_id = json.loads(out).get("run_id") if rc == 0 else None
        if not run_id:
            return True, "no run: pass run_id, or call from a run (HOLON_RUN_TOKEN)"
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
            json.dump(arguments.get("result"), fh)
        try:
            rc, out, err = _run_cli(["submit", run_id, "--file", fh.name])
        finally:
            os.unlink(fh.name)
        return rc != 0, out.strip() or err.strip()
    # an unknown tool and a chair-only command are the same answer: the allowlist is the boundary,
    # so a name outside it is refused rather than served from the full registry
    cmds = [c for c in REGISTRY if c.path in agent_commands()]
    if not _all_tools():
        cmds = [c for c in cmds if _tier_of(c) == "core"]
    cmd = next((c for c in cmds if _tool_name(c.path) == name), None)
    via_family_door = False
    if cmd is None:
        # the family door: one tool per family, chosen by `action`
        via_family_door = True
        cmd = next((c for c in cmds if len(c.path) > 1 and _tool_name((c.path[0],)) == name
                    and " ".join(c.path[1:]) == arguments.get("action")), None)
        if cmd is None:
            family = [c for c in cmds if len(c.path) > 1 and _tool_name((c.path[0],)) == name]
            if family:
                acts = ", ".join(sorted({" ".join(c.path[1:]) for c in family}))
                return True, (f"unknown tool {name}: it takes an action, and {arguments.get('action')!r} "
                              f"is not one of [{acts}]; `holon {name[6:]} <action> --help` is the same surface")
            return True, (f"unknown tool {name}: the allowlist is the boundary; "
                          f"`holon help --compact` lists every door your stage opens")
    argv, opts = list(cmd.path), []
    for a, kw in cmd.args:
        spec = _arg_schema(a, kw)
        if spec is None:
            continue
        key, s, _, positional = spec
        if via_family_door and key == "action":
            continue
        if key not in arguments or arguments[key] is None:
            continue
        v = arguments[key]
        if positional:
            argv += [str(i) for i in v] if s["type"] == "array" else [str(v)]
        elif s["type"] == "boolean":
            if v:
                opts.append(a[0])
        elif s["type"] == "array":
            for item in v:
                opts += [a[0], str(item)]
        else:
            opts += [a[0], str(v)]
    rc, out, err = _run_cli(argv + opts, readonly=not cmd.mutates)
    if rc == 3:
        return False, out.strip() or "nothing to do"
    return rc != 0, out.strip() or err.strip() or f"exit {rc}"


def handle(msg: dict) -> dict | None:
    mid, method = msg.get("id"), msg.get("method")
    if mid is None:  # a notification (e.g. notifications/initialized): no reply
        return None
    try:
        if method == "initialize":
            requested = (msg.get("params") or {}).get("protocolVersion") or PROTOCOL
            result = {"protocolVersion": requested, "capabilities": {"tools": {"listChanged": False}},
                      "serverInfo": {"name": "holon", "version": __version__},
                      "instructions": "Holon: you are an employee of an organization. Call holon_whoami first; "
                                      "hand in your stage result with holon_submit."}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            # The lens is applied HERE, at the door a real harness reads, not only in `tools()`.
            # The door's own run token names the run's stage, so a body's harness is handed the
            # posture-narrowed surface without the caller asking for it -- the same answer
            # `tools(stage=_run_stage())` gives, on the path every mounted employee uses.
            result = {"tools": tools(stage=_run_stage())}
        elif method == "tools/call":
            p = msg.get("params") or {}
            is_error, text = call(p.get("name", ""), p.get("arguments") or {})
            result = {"content": [{"type": "text", "text": text}], "isError": is_error}
        else:
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"no method {method}"}}
    except Exception as e:  # a failing tool must not take the server down
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": f"{type(e).__name__}: {e}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def serve(stdin=None, stdout=None) -> None:
    stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            reply = handle(msg) if isinstance(msg, dict) else None
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve()

"""`holon mcp`: the organization as MCP tools, authenticated by the environment the harness passes on."""

import ast
import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

from holon import mcp
from holon.cli import REGISTRY, _positional_flags
from tests.helpers import KernelCase

REPO = Path(__file__).resolve().parents[1]


def _full_tools() -> list[dict]:
    """The FULL agent surface (`--all-tools`).

    Sprint 6 made the default `tools()` publish the `core` tier only — a context-budget VIEW,
    never a fence (`test_cli_mcp_tiers` pins that). The guards in this file measure the FENCE:
    actor-class reachability, door coverage and argument obtainability, which are properties of
    `agent_commands()`, not of which tier a command is filed under. They therefore run against
    the full surface, where every agent-reachable command is published."""
    with mock.patch.dict(os.environ, {"HOLON_MCP_ALL_TOOLS": "1"}):
        return mcp.tools()


class Protocol(KernelCase):
    def test_tools_come_from_the_registry_and_exclude_chair_commands(self):
        # W2-2: families are published as one action-parameterised DOOR (`holon_memory` takes an
        # `action`), so the pinned surface is a door name plus the actions it opens, not 97 tool
        # names. `whoami`/`submit` stay typed tools: a body cannot work without its identity and a
        # way to hand its result in, and they take no action.
        props = {t["name"]: t for t in mcp.tools()}
        self.assertIn("holon_memory", props, "the memory family is one door, not 16 tools")
        actions = props["holon_memory"]["inputSchema"]["properties"]["action"]["enum"]
        self.assertIn("search", actions, "the pre-flight search the W2-2 skills mandate is reachable")
        for typed in ("holon_whoami", "holon_submit"):
            self.assertIn(typed, props)
            self.assertNotIn("action", props[typed]["inputSchema"]["properties"],
                             "identity and result hand-in take no action")
        self.assertNotIn("holon_plan_approve", props, "a chair approval is not an agent door")
        self.assertNotIn("as_", json.dumps(mcp.tools()), "identity comes from the token, never an argument")

    def test_the_agent_fence_carries_the_knowledge_join_commands(self):
        # KB-2/KB-3 through the family doors: `memory episodes`, `playbook list`/`playbook show`,
        # `events`, `skill path` are the synthesis commands, and W2-2 publishes them as actions.
        props = {t["name"]: t["inputSchema"]["properties"] for t in _full_tools()}
        self.assertIn("search", props["holon_memory"]["action"]["enum"])
        self.assertIn("episodes", props["holon_memory"]["action"]["enum"])
        pb = props["holon_playbook"]["action"]["enum"]
        self.assertIn("list", pb)
        self.assertIn("show", pb)
        self.assertIn("holon_events", props, "the event stream is its own door (KB-3)")

    def test_the_allowlist_is_derived_from_the_actor_class_not_hand_listed(self):
        """F1: the fence was a hand-maintained tuple and drifted from the law the registry already
        states. `task list` was missing, so a mounted employee could not discover the work it was
        meant to claim. The list is now derived, and this proves the derivation round-trips: every
        exposed tool's actor class is one an employee may act under, and no chair or kernel command
        is reachable through `call` even though it is in the registry.

        The blocklist is not absolute: `AGENT_ALWAYS` restores the two tools a body cannot work
        without (`whoami` for its identity, `submit` to hand its result in), which are typed tools
        published separately rather than the generic flag-forwarding path. Every other blocklist
        entry stays out -- that difference is the whole rule, and it lives in one place."""
        from holon.mcp import agent_commands, AGENT_ALWAYS, AGENT_ACTORS
        exposed = set(agent_commands())
        for c in REGISTRY:
            if c.path in exposed:
                self.assertIn(c.actor, AGENT_ACTORS,
                              f"holon {' '.join(c.path)} (actor {c.actor}) is in the agent fence")
        for c in REGISTRY:
            if c.actor not in ("chair", "kernel") or " ".join(c.path) in mcp.AGENT_BLOCKLIST:
                continue
            self.assertNotIn(c.path, exposed,
                             f"holon {' '.join(c.path)} (actor {c.actor}) must not be exposed")
        always = set(AGENT_ALWAYS)
        # measured, not inspected: `whoami`, `submit` and `help` are the three a body cannot work
        # without -- its identity, the way it hands its result in, and the registry of everything
        # else -- so their exposure is a behaviour, not a constant. Every other blocklisted
        # command stays out. This catches an emptied AGENT_ALWAYS as readily as an overfull one,
        # because it asserts the reachable set, not the list that produced it.
        self.assertIn(("whoami",), exposed, "a body cannot reach its own identity")
        self.assertIn(("submit",), exposed, "a body cannot hand its result in")
        self.assertIn(("help",), exposed,
                      "a body cannot discover its own surface: the registry must be reachable")
        # The intersection is taken against AGENT_ALWAYS, not AGENT_BLOCKLIST: a restored command
        # is by definition NOT on the blocklist any more (AGENT_ALWAYS wins), so intersecting with
        # the blocklist measures the wrong set and reports [] for a correct fence. That is the
        # shape of the drift this guard exists to catch, arriving in the guard itself.
        restored = {" ".join(p) for p in exposed} & always
        self.assertEqual(restored, {"whoami", "submit", "help"},
                         f"exactly the restored commands are agent-reachable: {sorted(restored)}. "
                         "whoami, submit and help must be, and nothing else outside the actor "
                         "derivation may be")
        # and a still-blocklisted command really is out, so the blocklist is not decorative
        for name in ("lint", "skill check", "contract schemas", "mcp"):
            self.assertNotIn((name,), exposed, f"`{name}` is blocklisted and must stay out")


    def test_chair_actions_are_derived_from_the_actor_class_not_hand_listed(self):
        """The bot controls surface (2026-10-23): a chat channel offers buttons, and the set it may
        offer must come from the law the registry already states. A hand-listed twin would drift —
        the same defect as the MCP fence — and a drifted Chair surface is worse than an inert one:
        a button the Chair cannot press trains them to ignore the channel. So `chair_actions()` is
        derived, and this proves both halves: every chair-actor command is offered, and nothing an
        agent may reach is ever presented as a Chair action."""
        from holon.cli import chair_actions
        offered = set(chair_actions())
        # HALF 1: everything only the Chair may do is offered, or the channel cannot do its job.
        for c in REGISTRY:
            if c.actor == "chair":
                self.assertIn(c.path, offered,
                              f"holon {' '.join(c.path)} is chair-only but no button offers it")
        # HALF 2: nothing the kernel runs by itself (kernel, intake) is ever a Chair action.
        for c in REGISTRY:
            if c.actor in ("kernel", "intake"):
                self.assertNotIn(c.path, offered,
                                 f"holon {' '.join(c.path)} is {c.actor}, not a Chair action")
        # HALF 3, the one the first draft got wrong: `status` is `any` and `msg reply` is
        # `employee`, so a strict chair-only list would ship a channel with no landing screen
        # and no way to answer an employee. Those two actors are the shared surface and must be
        # offered too — which is safe precisely because the actor gate is enforced at the CLI
        # seam, so the bot pressing `status` and a body pressing `status` run the same command
        # under different principals.
        for path in (("status",), ("plan", "queue"), ("msg", "reply"), ("msg", "thread"),
                     ("task", "list"), ("org",), ("doctor",)):
            self.assertIn(path, offered,
                          f"holon {' '.join(path)} is the shared surface the channel is built on")
        self.assertIn(("plan", "approve"), offered, "the approval surface is the point of the channel")
        self.assertGreater(len(offered), 40, f"the Chair surface is large: {len(offered)}")

    def test_a_command_the_registry_declares_any_reaches_the_fence(self):
        """The drift guard's positive half: a command registered `any` is agent-visible the day it
        is registered, with no hand-listed step to forget. `task list` is the one the omission hid."""
        # THE REACHABLE SET, NOT THE LIST THAT PRODUCED IT. A subcommand is agent-reachable when
        # its family DOOR is published and the door's action enum contains it -- which is the same
        # question a caller asks before it can call. The old form (a tool per full path) is what
        # W2-2 collapsed, so the guard is rewritten against the published surface rather than
        # deleted: this is the drift test, and it must be stronger now, not weaker.
        all_tools = _full_tools()
        published = {t["name"]: t for t in all_tools}
        roots = {t["name"] for t in all_tools
                 if "action" not in t["inputSchema"]["properties"]}
        for c in REGISTRY:
            if c.actor not in ("any", "employee") or " ".join(c.path) in mcp.AGENT_BLOCKLIST:
                continue
            door = mcp._tool_name((c.path[0],))
            if len(c.path) == 1:
                self.assertIn(door, roots,
                              f"holon {' '.join(c.path)} is {c.actor} but has no door")
                continue
            self.assertIn(door, published, f"holon {' '.join(c.path)}: family '{door}' unpublished")
            tail = " ".join(c.path[1:])
            self.assertIn(tail, published[door]["inputSchema"]["properties"]["action"]["enum"],
                          f"holon {' '.join(c.path)}: the door does not open this action")
        task_actions = published["holon_task"]["inputSchema"]["properties"]["action"]["enum"]
        self.assertIn("list", task_actions, "the work a mounted employee must claim is discoverable")

    def test_no_exposed_tool_takes_an_argument_it_cannot_obtain(self):
        """F2: two of the exposed tools were unusable as shipped — `claim` and `run show` each take
        an id no exposed tool could produce, so the capability was inert rather than absent. Every
        required positional must now be obtainable from a lister the fence also exposes, or be
        supplied by identity (`whoami`) or be free text. This is the guard that makes F2 permanent."""
        # W2-2: `exposed` is still every agent-reachable command, because the argument contract
        # belongs to the command (the union schema's types are the command's types). The family
        # door makes each lister's ROW FIELDS reachable through `action: "list"` rather than a
        # separate tool name.
        exposed = {mcp._tool_name(c.path) for c in REGISTRY if c.path in mcp.agent_commands()}
        # the id-bearing field each exposed lister puts in its rows, so a required positional can be
        # checked against what an agent can actually obtain
        listers = {"holon_task_list": {"id", "root_id", "stage"},
                   "holon_emp_list": {"id", "employee"},
                   "holon_dept_list": {"slug", "id"},
                   "holon_plan_queue": {"id", "plan"},
                   "holon_kb_list": {"slug"},
                   "holon_schedule_list": {"id"},
                   "holon_operation_list": {"id"},
                   "holon_playbook_list": {"name"},
                   "holon_board_list": {"pack_id"},
                   "holon_msg_inbox": {"id"},
                   "holon_events": {"id"}}
        self.assertTrue(listers.keys() <= exposed, "every id lister the fence promises is exposed")
        # a required positional is obtainable when a lister emits a row field that names it: the
        # argparse dest (`task_id`, `employee`, `slug`, `ref`) against the row key (`id`, `employee`,
        # `slug`). `ref` and `objective_id` come from `plan queue` / `objective` rows.
        # The fields an exposed lister actually emits. `capability list` emits `unit`, so `cap store`
        # obtains the id it names — the set had drifted and this guard was red on a command that is
        # correct (pre-existing at 2fce74d; measured while landing `schedule show`).
        # `process_id` is emitted by `dept report` rows (one per process, actor `any`).
        obtainable = {"id", "task_id", "employee", "slug", "dept", "ref", "objective_id",
                      "stage", "root_id", "unit", "pack_id", "process_id"}
        for c in REGISTRY:
            if c.path not in mcp.agent_commands():
                continue
            for a, kw in c.args:
                if not a or a[0].startswith("-") or kw.get("nargs") in ("?", "*"):
                    continue
                # FREE TEXT BY CONSTRUCTION, ASKED OF THE SCHEMA RATHER THAN OF A NAME LIST.
                # This guard has always allowed free text -- its docstring says so -- but it
                # implemented that as ten hardcoded names (`query`, `title`, `path`, ...), so a
                # new freeform argument had to be added to the list or the guard failed on a
                # command that is correct. That is what happened: `dept run` takes a REMAINDER
                # passthrough (the script's own argv, typed by the caller, optional by
                # construction), and the guard demanded its name appear among the id fields an
                # exposed lister emits. `_arg_schema` already decides requiredness for the
                # published tool -- REMAINDER is not required -- so ask it instead of restating
                # the rule. The name list below still covers plain strings that are free text by
                # convention, which no schema can see.
                sch = mcp._arg_schema(a, kw)
                if sch is not None and (not sch[2] or kw.get("nargs") == argparse.REMAINDER):
                    continue
                kind = a[0]
                # identity supplies the run id; free text (a question, a query, a path) is the caller's own
                if kind in ("query", "question", "title", "path", "doc", "to", "body", "name", "verb",
                            "tokens", "run_id", "entrypoint", "action",
                            # `repo` names a git work tree and `driver` a harness driver — both
                            # are the caller's own free text, like `path`/`name` above
                            # (`policy install-hook`, `enter`; measured 2026-12-21).
                            "repo", "driver"):
                    continue
                # an id is obtainable when a lister emits it. `memory search` returns item rows
                # carrying `id`, so `item_id` counts even though no command is called `memory list`.
                # `msg inbox` emits message rows carrying `id`, which is how `msg reply` and
                # `msg thread` obtain the id they name.
                # `schedule list` emits each schedule under `id`, so `schedule_id` is obtainable
                # from it — the same shape as the two above, one surface down.
                aliases = {"item_id": "id", "message": "id", "schedule_id": "id"}
                self.assertIn(aliases.get(kind, kind), obtainable,
                              f"holon {' '.join(c.path)} requires {kind}, which no exposed lister emits")


    def test_handshake_and_unknown_methods(self):
        init = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                           "params": {"protocolVersion": "2024-11-05"}})
        self.assertEqual(init["result"]["protocolVersion"], "2024-11-05")
        self.assertIn("tools", init["result"]["capabilities"])
        self.assertIsNone(mcp.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        self.assertEqual(mcp.handle({"jsonrpc": "2.0", "id": 2, "method": "nope"})["error"]["code"], -32601)


class GatedCommands(KernelCase):
    """The `--force` gate exists because a one-tap surface could spend it by accident. The Chair's
    control surface is being built on these tools, so the question is whether an employee session
    can reach a destructive command at all.

    Measured: `tools()` publishes only `agent_commands()`, which `call()` enforces again by name.
    None of the registry's four gated commands (gc, keys gc, restore, isolation apply) appear, and
    each is refused as an unknown tool. Derived from the registry, not restated: gating a command
    that is also in `AGENT_ACTORS` would publish it, so the guard is the intersection."""

    def test_no_gated_command_reaches_an_agent_session(self):
        from holon import mcp
        from holon.cli import REGISTRY
        published = {t["name"] for t in mcp.tools()}
        gated = [" ".join(c.path) for c in REGISTRY
                 if "--force" in [a[0] for a, _ in (c.args or [])]]
        self.assertTrue(gated, "the registry gates at least one command, or this guard is moot")
        for path in gated:
            tool = "holon_" + "_".join(p.replace("-", "_") for p in path.split())
            self.assertNotIn(tool, published,
                             f"`holon {path}` is gated with --force and published to an employee "
                             f"session as {tool}: a one-tap surface could spend the force")
            ok, text = mcp.call(tool, {"force": True})
            self.assertTrue(ok, f"{tool} must be refused by name, not reachable: {text[:80]}")

    def test_the_gate_is_not_derivable_from_the_employee_actor_class(self):
        """The guard above only holds while the gated commands stay outside `AGENT_ACTORS`. If one
        is ever re-assigned to an actor class an employee holds, the tools list would publish it and
        the previous test would catch it -- this makes the invariant explicit rather than incidental."""
        from holon import mcp
        from holon.cli import REGISTRY
        gated_paths = {" ".join(c.path) for c in REGISTRY
                       if "--force" in [a[0] for a, _ in (c.args or [])]}
        leaked = gated_paths & {" ".join(p) for p in mcp.agent_commands()}
        self.assertEqual(leaked, set(),
                         f"a gated command is in an agent actor class: {sorted(leaked)}")


class OverStdio(KernelCase):
    def session(self, env, *calls):
        msgs = [{"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": mcp.PROTOCOL}},
                {"jsonrpc": "2.0", "method": "notifications/initialized"}]
        msgs += [{"jsonrpc": "2.0", "id": i + 1, "method": "tools/call", "params": {"name": n, "arguments": a}}
                 for i, (n, a) in enumerate(calls)]
        full = {**os.environ, "PYTHONPATH": str(REPO), "HOLON_HOME": str(self.home.root), **env}
        p = subprocess.run([sys.executable, "-m", "holon", "mcp"], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                           capture_output=True, text=True, env=full, timeout=120)
        replies = [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
        self.assertEqual(len(replies), len(calls) + 1, p.stderr)
        return [(r["result"]["isError"], r["result"]["content"][0]["text"]) for r in replies[1:]]

    def test_an_observe_stage_agent_works_and_submits_through_tools(self):
        self.k.auth.init_chair_key()
        t = self.add(dept="eng")
        self.k.memory.add_item("dept:eng", "fact", "Greeting files live at the repository root", "test")
        c = self.k.claim("plan", self.hod)
        # a workdir is single-flight: the first claim's run still holds self.workdir
        other_dir = self.tmp / "other-work"; other_dir.mkdir()
        other = self.k.claim("plan", self.hod,
                             task_id=self.add("other", dept="eng", workdir=str(other_dir))["id"])
        env = {"HOLON_RUN_TOKEN": c.token, "HOLON_CHAIR_KEY_FILE": str(self.tmp / "absent.key")}
        (who_err, who), (s_err, found), (o_err, _), (sub_err, sub) = self.session(
            env, ("holon_whoami", {}), ("holon_memory_search", {"query": "greeting files"}),
            ("holon_submit", {"run_id": other.run["id"], "result": self.plan_env()}),
            ("holon_submit", {"result": self.plan_env()}))
        self.assertFalse(who_err)
        self.assertEqual(json.loads(who)["stage"]["stage"], "plan")
        self.assertIn("You are Bo", json.loads(who)["identity"])
        self.assertIn("repository root", found)
        self.assertTrue(o_err, "a token covers only its own run")
        self.assertFalse(sub_err, sub)
        self.assertEqual(self.pipeline_of(t)[-1], ("approve", "ready"))

    def test_without_a_token_or_key_tools_are_read_only(self):
        self.k.auth.init_chair_key()
        self.add(dept="eng")
        (err, text), = self.session({"HOLON_CHAIR_KEY_FILE": str(self.tmp / "absent.key")},
                                    ("holon_msg_send", {"to": "dept:eng", "body": "hello"}))
        self.assertTrue(err)
        self.assertIn("is for the employee actor class", text)


    def test_an_employee_can_read_an_exposed_command_whose_write_is_the_chairs_alone(self):
        """F-A's safety proof: the derivation exposes `charter authority` (actor `any`) although it
        `mutates`, because the write path inside the command checks the principal. An employee must
        read the authority table and be refused the write, through the same MCP path a harness uses."""
        self.k.auth.init_chair_key()
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        env = {"HOLON_RUN_TOKEN": c.token, "HOLON_CHAIR_KEY_FILE": str(self.tmp / "absent.key"),
               # `charter` is an ops-tier family: reachable on the full agent surface, which is
               # the surface this fence guard measures (the tier is a view, not the fence).
               "HOLON_MCP_ALL_TOOLS": "1"}
        (is_err, read), = self.session(env, ("holon_charter_authority", {}))
        self.assertFalse(is_err, read)
        self.assertIn("emp:", read)
        (is_err, refused), = self.session(env, ("holon_charter_authority",
                                                {"set_for": self.hod, "task_class": "*", "max_grade": "G9"}))
        self.assertTrue(is_err, "an employee must not widen its own authority through the fence")
        self.assertIn("only the Chair", refused)


class SubmitSchema(KernelCase):
    """G-b (measured 2026-10-21): what `holon_submit` publishes about the envelope's shape.

    The tool's schema is the only thing a client can coerce *to*. Publishing a free-form object
    means the client guesses — and the guess it made (an untyped array becomes `{"item": …}`) lost a
    real body's work. The kernel already knows the shape; the tool must publish it.
    """

    def _submit_tool(self):
        return next(t for t in mcp.tools() if t["name"] == "holon_submit")

    def test_an_employee_sees_one_copy_of_every_tool(self):
        """S1 (2026-10-26 two-repo audit): `tools()` hard-codes `holon_whoami` and
        `holon_submit`, then loops `agent_commands()` — which restores both over the blocklist
        through `AGENT_ALWAYS` — so each is published twice (measured: 60 tools, 58 unique).

        The harm is not the count. A client resolves a tool list by name, which is the normal
        `{t["name"]: t for t in tools()}` pattern, and a dict keeps the LAST duplicate. The
        derived copy — the loop's, built from argparse — carries `run_id` and `file` and **no
        `result`**, so a client that validates against what it resolved tells a body to hand in a
        `result` the schema it was given never named. The hand-written copy carries `result`; the
        one that wins does not.

        `AGENT_ALWAYS` is load-bearing (it is how `submit` and `whoami` reach the fence at all),
        so the fix belongs where the duplicate is created, not in the fence."""
        tools = mcp.tools()
        names = [t["name"] for t in tools]
        dupes = {n for n in names if names.count(n) > 1}
        self.assertEqual(dupes, set(), f"no tool is published twice: {sorted(dupes)}")

    def test_the_tool_a_dict_resolving_client_gets_carries_result(self):
        """The clause the `next(...)` helper above cannot see. That helper takes the FIRST copy,
        which is the hand-written one that carries `result` — so the schema tests below pass while
        the copy a real client resolves is the argparse-derived one that does not.

        This resolves the list the way a client does and asserts against what survives."""
        resolved = {t["name"]: t for t in mcp.tools()}
        self.assertIn("holon_submit", resolved)
        props = resolved["holon_submit"]["inputSchema"]["properties"]
        self.assertIn("result", props,
                      "a client that resolves by name must be given `result`, not left to invent it")
        self.assertIn("run_id", props)

    def test_published_schema_names_the_envelopes_fields(self):
        schema = self._submit_tool()["inputSchema"]["properties"]["result"]
        props = schema.get("properties") or {}
        self.assertTrue(props, "the client is told the field types, not left to guess")
        for field in ("kind", "steps", "writes", "external_effects", "findings"):
            self.assertIn(field, props, f"{field} is a field the client must type correctly")

    def test_a_list_field_is_published_as_an_array(self):
        """The defect this repairs: a list field published with no type arrives wrapped.
        Every list field the contract names is published as an array."""
        schema = self._submit_tool()["inputSchema"]["properties"]["result"]
        variants = schema.get("oneOf") or [schema]
        for name in ("steps", "writes", "external_effects", "learnings"):
            typed = [s for v in variants for k, s in (v.get("properties") or {}).items() if k == name]
            if not typed:
                continue
            # `steps` is text-or-list in the contract, so it is a oneOf — every other list field is
            # a plain array. What matters in both: a list is ADMITTED, and named as the type to
            # coerce to, which is what the client had no way to learn before.
            spec = typed[0]
            admits_list = spec.get("type") == "array" or "array" in json.dumps(spec)
            self.assertTrue(admits_list, f"{name} admits a list, published as {json.dumps(spec)[:80]}")

    def test_the_stage_less_server_publishes_types_too(self):
        """A server started with no run token (`_run_stage()` is None) is the one a hand-started
        probe hits, and it is where the free-form object came back. The contract's types must be
        published there too — the shape repair is not conditional on having a token."""
        schema = mcp._result_schema_for_stage(None)
        self.assertTrue(schema.get("properties") or schema.get("oneOf"),
                        "a server with no token still publishes types")

    def test_a_real_submit_call_is_accepted_against_the_published_schema(self):
        """The schema is not decoration: an envelope it describes is the envelope the kernel accepts."""
        self.k.auth.init_chair_key()
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        env = self.plan_env(external_effects=[])
        for field in ("steps", "writes", "external_effects"):
            self.assertIsInstance(env.get(field), list, f"{field} is a list in the canonical envelope")
        got = self.k.submit(c.run["id"], env)
        self.assertEqual(got["approval"]["stage"], "approve")

    def test_the_field_a_body_declares_empty_is_published(self):
        schema = self._submit_tool()["inputSchema"]["properties"]["result"]
        self.assertIn("external_effects", schema["properties"],
                      "a field a body may declare empty is published, so its emptiness is intended")


class ArgumentNames(OverStdio):
    """G-c (measured 2026-10-21): the names a runtime sends, and the names the CLI accepts.

    The operant body's own lesson: `holon_dept_roles` sent `{"slug": "conformance"}` and came back
    "unrecognized arguments: --slug". Its native tool layer built `--slug` from the MCP schema's
    property name — which is the name the kernel publishes. A tool that names a property `slug` and
    then rejects `--slug` publishes a contract its own client cannot follow.

    The kernel already marks these `"positional": true` (H-14). A runtime that reads the marker
    sends the value bare; one that does not sends `--name`. Both must work, because the kernel
    publishes the name either way and cannot dictate which runtime reads the marker."""

    def _session_with_token(self):
        self.k.auth.init_chair_key()
        self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        # full agent surface: these guards measure the actor-class fence, and ops-tier families
        # (`playbook`, `charter`, ...) are published there, not on the default core-tier view.
        return {"HOLON_RUN_TOKEN": c.token, "HOLON_CHAIR_KEY_FILE": str(self.tmp / "absent.key"),
                "HOLON_MCP_ALL_TOOLS": "1"}

    def test_a_named_property_sent_as_a_flag_is_accepted(self):
        """The CLI, reached the way a native tool layer reaches it, must accept the name the MCP
        schema publishes. This is the operant body's exact call: `--slug`, answered with a usage
        dump."""
        env = self._session_with_token()
        (err, text), = self.session(env, ("holon_dept_roles", {"slug": "eng"}))
        self.assertFalse(err, text)
        # the same name, sent the way a runtime that ignores the positional marker builds it:
        argv = _positional_flags(["--json", "dept", "roles", "--slug", "eng"])
        self.assertEqual(argv, ["--json", "dept", "roles", "eng"], "the published name is accepted")

    def test_a_property_that_is_not_a_positional_keeps_failing(self):
        """The normalizer rewrites only what the command names as a positional. An unknown flag, and
        a name that belongs to another command, must still be rejected: a tolerance that silently
        swallowed every `--flag` would hide real mistakes."""
        self.assertEqual(_positional_flags(["dept", "roles", "--bogus", "eng"]),
                         ["dept", "roles", "--bogus", "eng"], "an unknown flag is left to fail")
        self.assertEqual(_positional_flags(["memory", "search", "--slug", "eng"]),
                         ["memory", "search", "--slug", "eng"],
                         "`slug` is not a positional of memory search")

    def test_the_submit_run_id_flag_is_normalized(self):
        """`run_id` is a positional of `submit`, so the flag form a runtime derives is accepted —
        this is the second reported rejection, on the tool whose failure loses a body's work."""
        rid = "run_01M5DX8EBA18TZVX5385Y2CACJ"
        self.assertEqual(_positional_flags(["submit", "--run_id", rid]), ["submit", rid])

    def test_a_positional_property_sent_bare_still_works(self):
        env = self._session_with_token()
        (err, text), = self.session(env, ("holon_playbook_list", {}))
        self.assertFalse(err, f"the bare form the marker asks for is accepted: {text}")

    def test_the_submit_run_id_sent_as_a_flag_is_accepted(self):
        """The same runtime shape, on the tool whose failure loses a body's work: `run_id` sent as
        `--run_id` was the second reported rejection."""
        self.k.auth.init_chair_key()
        t = self.add(dept="eng")
        c = self.k.claim("plan", self.hod)
        # a workdir is single-flight: the first claim's run still holds self.workdir
        other_dir = self.tmp / "other-work"; other_dir.mkdir()
        other = self.k.claim("plan", self.hod,
                             task_id=self.add("other", dept="eng", workdir=str(other_dir))["id"])
        env = {"HOLON_RUN_TOKEN": other.token, "HOLON_CHAIR_KEY_FILE": str(self.tmp / "absent.key")}
        (err, text), = self.session(env, ("holon_submit", {"run_id": other.run["id"],
                                                      "result": self.plan_env()}))
        self.assertFalse(err, f"run_id names the run: {text}")
        self.assertEqual(self.pipeline_of(t)[-1], ("plan", "claimed"),
                         "a token covers only its own run: the other run's id is not a submission")



class OneFence(unittest.TestCase):
    """Two gates over one registry must give one answer. They did not.

    Measured 2026-10-24: `mcp.agent_commands()` derived 54 commands from actor classes, and the
    broker gate admitted 57 -- the difference being exactly `help`, `submit` and `whoami`, the
    three `AGENT_BLOCKLIST` names the fence refuses on purpose. `BROKER_EXTRA` in `cli.py` is a
    hand-maintained escape hatch that hands them back through the other door, so a body mounted
    as MCP is refused `holon_submit` while a body routed through the broker is allowed the same
    verb. The 2026-10-21 ledger row fixed the MCP fence's hand-maintained list and left the
    broker's in place, which is the same defect one file over.

    The contract: one derivation, consumed by both gates. An agent's reach is `agent_commands()`,
    whichever transport it arrived on -- a fence with two answers is a fence nobody can reason
    about, and it is exactly the class that made `task list` unreachable for a month.
    """

    def test_the_broker_gate_admits_exactly_the_derived_fence(self):
        """The broker's own gate holds no second list. Calling the CLI the way the broker calls
        it (`main(..., broker={})`) is the measurement, not inspecting a constant: a second
        hand-maintained tuple would make a blocked command succeed through this gate alone.

        The allowed side uses `plan queue`, which parses with no positional arguments. That
        matters for what this guard can see: a `FORBIDDEN` return is the gate's verdict, but
        an argparse usage error raises `SystemExit`, which propagates and *errors* this test
        rather than passing it -- so an argv that could fail argparse would make the guard
        fail for a reason other than the gate. An argv that always parses keeps the assertion
        about the gate alone.

        **`help` MOVED FROM THE REFUSED SIDE TO THE ADMITTED SIDE, and this guard moved with it.**
        It used to assert `help` was refused through the broker, on the grounds that
        `mcp.tools()` publishes every tool's schema. That is true of the MCP door and irrelevant
        here: the broker check runs BEFORE the `help` special-case, so a body on the CLI/broker
        path could not list its own commands -- measured 2026-11-16, rc=4 "not available to
        agents" while `status` answered on the same path. `help` takes no home and writes
        nothing, so there was nothing for the fence to protect. A still-blocklisted command
        (`lint`) now carries the refused-side assertion instead, so the guard keeps testing
        that the gate holds a fence rather than merely that one name is on a list."""
        import holon.cli as cli
        # a still-blocklisted command through the broker must be refused
        rc = cli.main(["lint"], broker={"token": None, "key": None, "files": {}, "stdin": ""})
        self.assertEqual(cli.FORBIDDEN, rc,
                         "the broker admitted `lint`, a blocklisted command: the gate carries a "
                         "list of its own again")
        # and `help` -- the registry itself -- must now reach a body through the same gate
        rc = cli.main(["help"], broker={"token": None, "key": None, "files": {}, "stdin": ""})
        self.assertNotEqual(cli.FORBIDDEN, rc,
                            "the broker refused `help`: an agent cannot discover its own surface")
        # and a command an agent needs must pass the gate: `plan queue` takes no positional, so
        # nothing downstream can fail it, and a non-FORBIDDEN exit is the gate letting it through
        rc = cli.main(["plan", "queue"], broker={"token": None, "key": None, "files": {}, "stdin": ""})
        self.assertNotEqual(cli.FORBIDDEN, rc,
                            "the broker refused `plan queue`: the work an agent must claim is "
                            "unreachable through the transport agents actually use")
        self.assertIsInstance(rc, int, "`plan queue` never reached the gate: this guard cannot "
                                      "tell past-the-gate from refused-at-it with this argv, and a "
                                      "SystemExit escaping would error the test rather than lie")

    def test_both_gates_agree_for_every_registry_command(self):
        """The whole registry, both paths: nothing may cross one gate and be refused at the other.

        The measurement is the broker's real decision, not a second call to the derivation. The
        first version of this guard built its "broker" side from `mcp.agent_commands()` as well,
        so it compared the derivation with itself: it could not fail whatever the broker's own
        gate did, and it passed while a mutation re-admitted a blocklisted command through that
        gate. Every command's broker verdict now comes from calling `cli.main` the way the broker
        calls it, so the two answers come from two different places and can disagree.

        What "the gate let it through" means here, measured rather than assumed: a refusal carries
        one of two messages. `is not available to agents` is the fence's own; `is for the <role>
        actor class` is the actor-class check below it, which refuses regardless of the fence.
        Only the fence's message is compared -- a command refused for its actor class is not
        evidence about the fence, and comparing it would make this guard fail for a reason the
        fence has nothing to do with. Rows needing positionals to parse are recorded, not guessed:
        argparse exits the process on a usage error, and that exit is not the gate's verdict.

        What this guard covers, measured rather than assumed (2026-10-24): 45 of the registry's
        124 commands parse from a bare argv, so 79 are skipped -- and 32 of those are
        agent-reachable (`submit`, `memory add`, `msg send`, `recall` among them), which this
        guard therefore does not verify. That is a narrow guard, not a hole: the F8 guard
        (`test_a_command_the_registry_declares_any_reaches_the_fence`) covers the other 32 by
        asserting every agent-reachable command publishes its tool (56 of 56 today), and the
        allowlist guard holds the restore list. Together they cover the agent-reach surface; this
        one is the piece that calls the broker instead of inspecting the derivation. The skipped
        rows are still checked against their own required arguments below, so a row skipped by
        parsing cannot be skipped by mistake."""
        import holon.cli as cli
        derived = {" ".join(p) for p in mcp.agent_commands()}
        blocked = set(mcp.AGENT_BLOCKLIST)
        unreached, wrong = [], []
        for c in REGISTRY:
            name = " ".join(c.path)
            err = io.StringIO()
            try:
                with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                    rc = cli.main(list(c.path), broker={"token": None, "key": None,
                                                        "files": {}, "stdin": ""})
            except SystemExit:
                unreached.append(name)  # argparse refused the bare argv: the gate was never reached
                continue
            # the fence's own refusal, distinguished from the actor-class refusal below it
            by_fence = rc == cli.FORBIDDEN and "is not available to agents" in err.getvalue()
            via_broker = not by_fence
            via_mcp = name in derived
            if via_mcp != via_broker:
                wrong.append(f"{name} (mcp={via_mcp}, broker={via_broker}, actor={c.actor}, "
                             f"blocked={name in blocked})")
        self.assertEqual([], wrong,
                         "a command crosses the two gates differently: " + "; ".join(wrong))
        # The rows the bare argv could not reach are named, not silently counted as agreement: a
        # command that stops parsing here was never asked whether the fence admitted it, so it
        # would be dishonest to report it as agreeing. Every such row must be a command whose
        # parser required something -- otherwise the argv reached nothing when it should have.
        for n in unreached:
            cmd = next(c for c in REGISTRY if " ".join(c.path) == n)
            # the bare argv stopped parsing because argparse needed something: a required
            # positional or an `--option` marked `required`. Either way the command never
            # reached the fence, so it must be one of those, or the argv reached nothing when
            # it should have got to the gate and asked it.
            needed = [a for a in cmd.args
                      if a[1].get("required")
                      or (a[0] and not str(a[0][0]).startswith("-")
                          and a[1].get("default") is None
                          and a[1].get("nargs") not in ("?", "*"))]
            self.assertTrue(needed,
                             f"`{n}` never reached the gate with a bare argv yet declares no "
                             f"required argument: the fence was not tested for it")


class KernelConstruction(unittest.TestCase):
    """G4, 2026-10-30: every `Kernel(` construction site says which mode it is in.

    Found by tracing `--mode ro` back through its callers: the door was threaded through the
    CLI's one construction site, and three others build a Kernel of their own -- and the one
    that matters most was opening **read-write as the Chair** to answer a question about which
    stage a run token's run is at. A read that opens the widest principal with the write door
    open is the 2026-10-24 audit row's defect one transport away, and it is invisible from the
    CLI because the CLI is not the one doing it.

    The rule is stated over the AST rather than enumerated, because a list of the sites is
    exactly the hand-maintained artefact the ledger's own entropy rows keep finding: the broker
    gate's `BROKER_EXTRA`, the MCP fence's hand-listed tuple, the allowlist that drifted from
    the actor class. A list needs updating every time someone adds a site; a rule does not.

    A site is in violation when it passes NEITHER `readonly=` NOR `actor=`. Passing neither is
    the signature of a construction that never considered either question -- the default is
    read-write chair, which is the widest thing the distribution can hand out. Asserting the
    keywords are present is not asserting a value: the values are the caller's to choose, and
    a conformance harness that dispatches real work is right to take read-write. What the guard
    can say is that the caller decided.
    """

    def test_every_kernel_construction_says_its_mode_and_its_actor(self):
        offenders = []
        for p in sorted((REPO / "holon").rglob("*.py")):
            try:
                tree = ast.parse(p.read_text())
            except SyntaxError:  # pragma: no cover
                continue
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
                if name != "Kernel":
                    continue
                keywords = {kw.arg for kw in node.keywords if kw.arg}
                if "readonly" not in keywords or "actor" not in keywords:
                    offenders.append(f"{p.relative_to(REPO)}:{node.lineno}")
        self.assertEqual(offenders, [],
                         "these `Kernel(` sites pass neither `readonly=` nor `actor=`, so they "
                         "silently take read-write AS THE CHAIR -- the widest principal and the "
                         "write door, for code that may only mean to read: " + ", ".join(offenders))

    def test_the_mcp_read_that_resolves_a_run_token_is_anonymous_and_read_only(self):
        """The behavioural half, because an AST guard proves a keyword was typed and not that
        the mode works. Two things are asserted that the AST guard cannot see, and the second
        is the one this guard's own draft got wrong: with the keywords present but their values
        reverted to the widest (`actor="chair", readonly=False`) -- a mutation that leaves the
        AST guard perfectly happy -- only a behavioural check notices. So the assertion is on
        the mode itself, not on a file-mtime diff that a snapshot taken at the wrong time
        cannot see."""
        import tempfile
        from holon.core.paths import Home
        from holon.execution.service import Kernel
        with tempfile.TemporaryDirectory() as d:
            home = Home(Path(d) / "home")
            Kernel(home).close()                 # a well-formed instance, then closed
            seen = {}
            real_init = Kernel.__init__

            def spy(self, h, *a, **kw):
                seen["readonly"] = kw.get("readonly", False)
                seen["actor"] = kw.get("actor")
                return real_init(self, h, *a, **kw)

            Kernel.__init__ = spy
            try:
                with mock.patch.dict(os.environ, {"HOLON_RUN_TOKEN": "not-a-token",
                                                  "HOLON_HOME": str(home.root)}):
                    self.assertIsNone(mcp._run_stage(),
                                      "an unreal token resolves no run, and the helper must say "
                                      "so rather than answer as the Chair")
            finally:
                Kernel.__init__ = real_init
            self.assertEqual(seen.get("readonly"), True,
                             "the MCP stage lookup opened the kernel read-WRITE: a helper that "
                             "reads one run's stage must not hold the write door")
            self.assertEqual(seen.get("actor"), "anonymous",
                             "the MCP stage lookup opened as the Chair: a run token is not the "
                             "Chair, so the constructor's principal must be the narrow one")


class TheSkillsAnEmployeeLoadsNameOnlyCommandsItCanReach(unittest.TestCase):
    """A skill an employee role loads must not name a command the broker refuses.

    The fence itself was well guarded (`test_the_agent_fence_is_derived_from_the_actor_class`);
    nothing guarded the OTHER direction -- whether the prose an employee reads names only what
    it may run. Measured 2026-11-16: `holon-memory` declares
    `roles: [head, researcher, planner, executor, verifier, steward]`, so every employee role
    loads it, and round 6 added a paragraph naming `memory promote`, `memory pin`,
    `memory unpin`, `memory retire` and `memory state` -- all five `actor=chair`. An employee
    following its own skill was refused by the broker, and the refusal names no alternative.

    The gap was introduced by the fix for a different finding: those five were added to close
    "58 of 158 commands appear in no authored prose", and the count went down while the
    reader who gained them could not use them. Naming a command is a promise that the reader
    can run it, so the prose and the fence have to be checked against each other.

    The assertion is on the JOIN, not on a list of five: any employee-loaded skill, any command
    it names, checked against the derived fence.
    """

    EMPLOYEE_ROLES = {"executor", "verifier", "researcher", "planner"}
    INVOCATION = re.compile(r"\$holon\s+([a-z][a-z0-9-]*(?:\s+[a-z][a-z0-9-]*){0,3})")

    def _employee_skills(self):
        out = []
        for f in sorted((REPO / "holon" / "skills").glob("*/SKILL.md")):
            head = f.read_text(encoding="utf-8", errors="replace")[:800]
            m = re.search(r"^roles:\s*\[(.*?)\]", head, re.M)
            if not m:
                continue
            roles = {r.strip() for r in m.group(1).split(",")}
            if roles & self.EMPLOYEE_ROLES:
                out.append(f)
        return out

    def test_no_employee_skill_names_an_unreachable_command_without_saying_so(self):
        """A command an employee cannot run is allowed in the prose ONLY if the paragraph marks
        it as the Chair's. Naming it plainly is the defect: the reader follows its own skill and
        is refused, and the refusal names no alternative."""
        from holon.mcp import agent_commands
        fence = {" ".join(t) for t in agent_commands()}
        known = {" ".join(c.path) for c in REGISTRY}
        offenders = []
        for f in self._employee_skills():
            text = f.read_text(encoding="utf-8", errors="replace")
            # the paragraph(s) that name unreachable commands must carry the marker
            paras = [p for p in text.split("\n\n")
                     if any(m.group(1) in known - fence for m in self.INVOCATION.finditer(p))]
            for p in paras:
                if "CHAIR" not in p.upper():
                    named = sorted({m.group(1) for m in self.INVOCATION.finditer(p)
                                    if m.group(1) in known - fence})
                    offenders.append(f"{f.parent.name}: {', '.join(named)}")
        self.assertEqual([], offenders,
                         "an employee-loaded skill names a command the broker refuses without "
                         "marking it as the Chair's: " + "; ".join(offenders))

    def test_the_chair_only_verbs_say_so(self):
        """The five verbs stay documented -- they are the answer to 'who curates memory' -- but
        the paragraph must mark them as the Chair's, or an employee reads them as theirs."""
        text = (REPO / "holon" / "skills" / "holon-memory" / "SKILL.md").read_text(
            encoding="utf-8", errors="replace")
        self.assertIn("CHAIR", text,
                      "the curation verbs are chair-only and the skill must say so")
        for verb in ("memory promote", "memory pin", "memory retire", "memory state"):
            self.assertIn(verb, text, f"{verb} is still documented, marked as the Chair's")


class OneArgSchemaNotTwo(KernelCase):
    """B8: two `_arg_schema` implementations already disagreed over a reachable command.

    `holon/mcp.py` declared its own `_arg_schema` beside `holon/cli.py`'s -- two functions with the
    same name and the same job, one per transport. cli's maps `type is float` to `"number"`; mcp's
    has no float branch and falls through to `"string"`. `holon window` is actor `any` with
    `arg("--hours", type=float)`, and it IS in `agent_commands()` -- so an MCP caller was told
    `--hours` was a string.

    The copies also disagreed on what to hide: cli drops `as_` AND `intake_key`, mcp drops only
    `as_`. That half is LATENT, not live -- `task add` is actor `intake`, which is not in
    `AGENT_ACTORS`, so no agent-reachable command carries `--intake-key` today. But a second copy of
    a schema is a second place to forget it.
    """

    def test_a_float_argument_is_not_published_as_a_string(self):
        """The live half: `holon window --hours` is reachable and typed float.

        `window` is an ops-tier family, so it publishes on the full agent surface
        (`--all-tools`), not the default core-tier view — the fence, not the tier,
        decides reachability here."""
        from holon import mcp
        tools = {t["name"]: t for t in _full_tools()}
        self.assertIn("holon_window", tools, "window is agent-reachable")
        hours = tools["holon_window"]["inputSchema"]["properties"].get("hours")
        self.assertIsNotNone(hours, "the schema must publish --hours")
        self.assertNotEqual("string", hours["type"],
                            "a float published as a string tells a caller to send text")

    def test_a_hidden_credential_argument_is_not_published(self):
        """The latent half, pinned so the second copy cannot forget it."""
        from holon import mcp
        tools = {t["name"]: t for t in mcp.tools()}
        for name, t in tools.items():
            props = t["inputSchema"]["properties"]
            self.assertNotIn("intake_key", props,
                             f"{name} publishes a door credential to a remote caller")
            self.assertNotIn("as_", props, f"{name} publishes --as")

    def test_there_is_only_one_arg_schema(self):
        """A source-level guard: mcp must DELEGATE, not carry a second copy of the builder.

        The defect was two functions with one name and one job, each with its own type mapping, and
        the two had already drifted. A thin adapter that calls `cli._arg_schema` and reshapes its
        answer is one builder; a second `if kw.get("type") is int` chain is the defect returning.
        """
        import inspect
        from holon import cli, mcp
        from holon.core import runtime_hooks
        src = inspect.getsource(mcp._arg_schema)
        self.assertIn('runtime_hooks.get("cli._arg_schema")', src,
                      "mcp must delegate to cli's builder via runtime_hooks")
        self.assertIs(runtime_hooks.get("cli._arg_schema"), cli._core._arg_schema,
                      "runtime_hooks must bind directly to cli._core._arg_schema")
        self.assertNotIn('kw.get("type") is int', src,
                         "a second type mapping is the drift this replaces")
        self.assertIn('kw.get("type") is float', inspect.getsource(cli._arg_schema),
                      "and cli's is the one that knows float")

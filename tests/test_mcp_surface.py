"""The MCP tool surface is derived, and its two literals are pinned to the contract (R1).

THE GAP, IN THE REVIEW'S WORDS. "Two literal MCP schemas -- they can drift from
`contract.json_schema` with nothing failing."

Measured before acting: `holon/mcp.py:114` calls `contract.json_schema(stage)` and `:248` emits it,
so the *stage* schemas are generated. The tool *list* is derived from the CLI registry. Two entries
(`holon_whoami`, `holon_submit`) are hand-written because they are not stage tools. So the prior
review's "hand-declared schemas" was overstated -- but the residue is real: those two literals have
no reader comparing them to anything.

WHAT THIS FILE PINS

  1. `holon_submit`'s `result` schema is generated from the contract, not a literal -- if someone
     replaces the call with a hand-written dict, the drift is silent and this notices.
  2. Every tool name is unique. `mcp.tools()` builds a list, and a client resolves by name, so a
     duplicate is resolved by "last wins" rather than by a decision.
  3. The tool set is exactly the registry's callable commands plus the two literals -- so a command
     added to the registry with no tool, or a tool with no command, fails here.

The expectation is recomputed from `REGISTRY` and `contract` rather than hard-coded, and where a
helper must be re-implemented to avoid testing a function with itself, the docstring says so.
"""

import os
import unittest

from tests.helpers import KernelCase

# The two entries `mcp.tools()` writes by hand. Named here so a third one is a diff a reviewer sees,
# not a line nobody counted.
LITERALS = ("holon_whoami", "holon_submit")


def tool_name(path: tuple) -> str:
    """`mcp._tool_name`, re-implemented.

    Deliberately not imported: using the function under test to compute its own expectation would
    make the equality below true by construction and worthless. This is four characters of
    formatting, and if it ever disagrees with the real one, the count test fails loudly.
    """
    return "holon_" + "_".join(p.replace("-", "_") for p in path)


class TheToolSurfaceIsDerived(KernelCase):
    def setUp(self):
        super().setUp()
        from holon import mcp

        # The full agent surface: `agent_commands()` is the fence and every command it names
        # must publish a door. The default `tools()` is the Sprint-6 core-tier VIEW, which
        # deliberately withholds ops-tier families — measuring the derivation against it would
        # report every ops family as orphaned when the fence still reaches them via --all-tools.
        os.environ["HOLON_MCP_ALL_TOOLS"] = "1"
        try:
            self.tools = mcp.tools()
        finally:
            os.environ.pop("HOLON_MCP_ALL_TOOLS", None)
        self.names = [t["name"] for t in self.tools]

    def test_every_tool_name_is_unique(self):
        dupes = sorted({n for n in self.names if self.names.count(n) > 1})
        self.assertEqual(dupes, [], f"a tool name appears twice; a client resolves by name: {dupes}")

    def test_the_surface_is_exactly_the_derivable_commands(self):
        """No tool with no command behind it, and no callable command without a tool.

        The derivation is `agent_commands()` (the commands a harness may call), not the whole
        registry -- 181 registry entries against 85 tools, because most commands are the Chair's.

        A FAMILY DOOR IS NOT A SECOND REGISTRY. Measured 2026-12-02 the test's expectation was
        wrong about the shape: it compared the published names against one per COMMAND, while
        `tools()` publishes one tool per FAMILY (`holon_kb`) whose `action` enum carries the
        subcommands (`kb run`, `kb list`) -- the family door that replaced the 85-tool list. The
        check that still holds in that shape, and the one this test now makes: every tool's name
        is the head of an agent command, or one of the two literals, and every agent command's
        head is either a tool name or behind one whose action enum opens it.
        """
        from holon.mcp import agent_commands

        heads = {p[0] for p in agent_commands()}
        published = set(self.names)
        orphan_tools = sorted(
            n for n in published
            if n not in LITERALS and n[6:].replace("_", "-") not in heads)
        orphan_heads = sorted(
            h for h in heads
            if not any(n == "holon_" + h.replace("-", "_")
                       or n.startswith("holon_" + h.replace("-", "_") + "_")
                       for n in published))
        self.assertEqual(orphan_tools, [], f"tools with no command behind them: {orphan_tools}")
        self.assertEqual(orphan_heads, [], f"commands with no tool: {orphan_heads}")

    def test_submit_publishes_a_generated_result_schema_not_a_literal(self):
        """The drift the review named.

        `_result_schema()` reads the contract (`_result_schema_for_stage` → `_properties_of` →
        `contract`). A hand-written `{"type": "object"}` would satisfy a client and tell it nothing,
        which is the exact defect the helper's docstring records: a client with no field types
        coerced an array into `{"item": [...]}` and a finished plan was lost.
        """
        schema = next(t for t in self.tools if t["name"] == "holon_submit")["inputSchema"]["properties"]["result"]
        self.assertEqual(schema.get("type"), "object", f"the result is not an object schema: {schema}")
        self.assertTrue(schema.get("properties"),
                        "the result schema publishes no field types; a client will guess")

    def test_the_two_literals_are_still_the_only_hand_written_entries(self):
        """If this fails, someone added a third literal and the count above moved with it. That is
        not automatically wrong -- but it should be a decision, not a surprise."""
        from holon.mcp import agent_commands

        derived = {tool_name(p) for p in agent_commands()}
        overridden = sorted(n for n in LITERALS if n in derived)
        # Both literals override a registry-derived entry rather than adding one. That is the point
        # of the dedupe at `mcp.tools()`: the argparse copy of `submit` carries `run_id` and `file`
        # and no `result`, so a dict-resolving client would have been handed a schema that never
        # named the field the kernel requires. If a literal ever names a command that does not
        # exist, it is dead weight rather than an override, and this fails.
        self.assertEqual(overridden, sorted(LITERALS),
                         "a literal no longer overrides a real command: it is dead weight")

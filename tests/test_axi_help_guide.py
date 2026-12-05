"""Phase 4 Task 1: AXI CLI compression -- grouped `--help`, `holon guide`, compact doctor.

Zero-mock: the real registry, the real parser, a real temp $HOLON_HOME. The CLI
is driven in-process (`cli.main`) so the module stays fast enough for the fast
tier -- a subprocess per assertion would push `test-fast.sh` past its budget.

    grouped --help completeness   every top-level family lands in exactly one
                                  task group, and the new commands appear.
    guide compactness             the cold-start orientation is token-bounded
                                  and `--json` is structured.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from holon import cli
from holon.cli import REGISTRY, grouped_help
from holon.cli._dispatch import HELP_GROUPS


def _cli(*args: str) -> tuple[int, str]:
    """Run the real CLI in-process; return (exit_code, stdout)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
        try:
            rc = cli.main(list(args))
        except SystemExit as e:          # argparse `--help`/`--version` exit during parse
            rc = e.code if isinstance(e.code, int) else 0
    return rc, buf.getvalue()


class GroupedHelpCompleteness(unittest.TestCase):
    """The task-oriented root help must account for every family exactly once."""

    def _top_level_families(self) -> set[str]:
        return {c.path[0] for c in REGISTRY}

    def test_every_top_level_family_is_in_exactly_one_group(self) -> None:
        seen: dict[str, int] = {}
        for _title, fams in HELP_GROUPS:
            for fam in fams:
                seen[fam] = seen.get(fam, 0) + 1
        families = self._top_level_families()
        missing = families - set(seen)
        self.assertEqual(missing, set(),
                         f"families with no task group (a cold agent cannot find them): {sorted(missing)}")
        dupes = {f: n for f, n in seen.items() if n > 1}
        self.assertEqual(dupes, {}, f"a family is listed under more than one group: {dupes}")
        ghost = set(seen) - families
        self.assertEqual(ghost, set(),
                         f"a group names a family that is not a registered command: {sorted(ghost)}")

    def test_the_grouped_help_names_the_new_commands(self) -> None:
        text = grouped_help()
        for needle in ("supervisor", "automation", "guide", "skill", "cap"):
            self.assertIn(needle, text, f"the grouped --help does not surface {needle!r}")

    def test_grouped_help_is_smaller_than_the_flat_index(self) -> None:
        # the regression this closes: a 185-line flat block. The grouped index is
        # bounded -- a cold read, not a scan.
        text = grouped_help()
        self.assertLess(len(text.splitlines()), 140,
                        "the grouped --help grew past a scannable size")
        self.assertIn("holon guide", text, "the grouped help must point at the orientation")

    def test_a_subcommand_help_is_unchanged_by_the_grouped_root(self) -> None:
        """`holon <cmd> --help` is still argparse's per-command help, not the group index."""
        home = tempfile.mkdtemp()
        rc, out = _cli("--home", home, "task", "add", "--help")
        self.assertEqual(rc, 0)
        self.assertIn("usage:", out)
        self.assertIn("--intent", out)
        self.assertNotIn("Execution & Work", out,
                         "a subcommand help must not render the root group index")


class GuideCompactness(unittest.TestCase):
    """`holon guide` is the token-bounded cold start; `--json` is structured."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.home = tempfile.mkdtemp()
        _cli("--home", cls.home, "init")

    def test_guide_is_compact(self) -> None:
        rc, out = _cli("--home", self.home, "guide")
        self.assertEqual(rc, 0)
        # a cold-start orientation, not a second full index: bounded lines and bytes.
        self.assertLess(len(out.splitlines()), 60, "guide grew past a compact orientation")
        self.assertLess(len(out), 4000, "guide is not token-bounded")
        self.assertIn("Common tasks", out)

    def test_guide_json_is_structured(self) -> None:
        rc, out = _cli("--home", self.home, "guide", "--json")
        self.assertEqual(rc, 0)
        payload = json.loads(out)
        self.assertEqual(set(payload), {"what", "groups", "workflows", "next"})
        self.assertTrue(payload["groups"])
        self.assertTrue(any(w["command"] == "holon doctor" for w in payload["workflows"]))

    def test_guide_needs_no_home(self) -> None:
        """Orientation answers before `init`, like `help`: the registry, not the instance."""
        rc, out = _cli("guide")
        self.assertEqual(rc, 0)
        self.assertIn("Common tasks", out)


if __name__ == "__main__":
    unittest.main()
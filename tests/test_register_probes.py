"""An `open` register row whose declared deliverables all exist is stale.

MEASURED 2026-11-22, from a fresh-context review round: four rows (M1-M4) were marked `open` and
fully built -- migrations `0008`/`0009`/`0010`, `holon/capabilities/dream.py`, `holon memory
revert`/`history`, `holon metrics --dept` -- so every plan built on the register was wrong.

`register_drift` already does this for `blocked` rows via commands. This is the same rule for
`open` rows via deliverables.

PROBES MUST BE PLURAL. A row whose single probe is "the migration exists" closes on the day the
migration lands while the feature is still half-built -- exactly M3's shape, where
`0009_dream.sql` was in and the leased engine was not.
"""
import unittest
from unittest import mock

from holon.integrity import lint

ROW = "| {rid} | {status} | **{item}** |\n"


class ARowWhoseProbesAllResolveIsStale(unittest.TestCase):

    def _check(self, item: str, status: str = "open") -> list:
        import tempfile
        from pathlib import Path
        d = Path(tempfile.mkdtemp(prefix="holon-regprobe-"))
        try:
            (d / "TODO.md").write_text("| id | status | item |\n|---|---|---|---|\n"
                                       + ROW.format(rid="M9", status=status, item=item))
            return lint.register_probes(d / "TODO.md")
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_a_row_whose_migration_and_module_both_exist_is_stale(self):
        found = self._check("`0008_memory_versions.py` + `holon/capabilities/dream.py`")
        self.assertEqual(1, len(found), "two probes, both resolved: the row is stale")
        self.assertIn("nothing left to wait for", found[0][1])

    def test_a_row_missing_one_probe_is_left_open(self):
        found = self._check("`9999_not_here.sql` + `holon/capabilities/dream.py`")
        self.assertEqual([], found, "one probe unresolved: the row still waits on something")

    def test_a_single_probe_is_not_enough(self):
        """The half-built trap: the migration lands, the engine does not."""
        # exactly one backticked deliverable: nothing else in the row looks like a probe
        found = self._check("ship `0008_memory_versions.py`")
        self.assertEqual([], found,
                         "a row with one probe closes on the day the migration lands, while the "
                         "feature is still half-built")

    def test_a_blocked_row_is_not_judged_here(self):
        """`register_drift` owns blocked rows; this rule owns open ones."""
        found = self._check("`0008_memory_versions.py` + `holon/capabilities/dream.py`",
                            status="blocked")
        self.assertEqual([], found)

    def test_a_row_with_no_recognisable_probes_is_left_alone(self):
        """M1 names no migration, module or command, so the rule cannot judge it -- and must not
        guess. Silence here is honesty, not a miss."""
        found = self._check("a prose row with `TRANSFERABLE_KINDS` and `consolidate`")
        self.assertEqual([], found)

    def test_the_pack_calls_it(self):
        """A correct rule nothing invokes is the defect this repo has measured twice.

        `pack_register` must call `register_probes`; otherwise the function is tested and the
        gate is not.
        """
        import inspect
        src = inspect.getsource(lint.pack_register)
        self.assertIn("register_probes", src,
                      "pack_register does not call register_probes, so no lint run reports a "
                      "stale row")

    def test_a_migration_named_with_the_wrong_extension_still_resolves(self):
        """A row is not a schema authority. M2 names `0008_memory_versions.sql` and the shipped
        file is `..._versions.py`, so a literal match never resolves and a BUILT row is never
        flagged. Match by stem."""
        found = self._check("`0008_memory_versions.sql` + `holon/capabilities/dream.py`")
        self.assertEqual(1, len(found), "a migration probe matches by stem, not by extension")

    def test_a_missing_test_function_keeps_the_row_open(self):
        """M3 promises `test_a_second_concurrent_run_fails_on_the_unique_index` and does not write
        it. The FILE exists, so a file-level probe called M3 finished while three of its tests were
        missing. A function name cannot be satisfied by a stub file."""
        found = self._check("`0008_memory_versions.py` + `test_no_such_test_anywhere`")
        self.assertEqual([], found,
                         "a row promising a test function that does not exist is still open")

    def test_a_present_test_function_lets_the_row_close(self):
        found = self._check("`0008_memory_versions.py` + `test_the_genome_pack_fails_loudly_when_the_distributions_lint_errors`")
        self.assertEqual(1, len(found),
                         "a promised test that IS written no longer holds the row open")

    def test_a_command_family_resolves(self):
        """`holon dream` is not a registered command; `dream run`, `dream report` and `dream
        revert` are, and the row means the group. A literal match called a built lane missing."""
        found = self._check("`0008_memory_versions.py` + `holon dream`")
        self.assertEqual(1, len(found), "a command probe resolves by family")
        # AND A MULTI-WORD COMMAND CARRYING A PLACEHOLDER. M2 writes
        # `holon memory revert <version_id>`; the old regex matched only `holon <one word>`, so the
        # row declared no command probe at all and the rule could not judge it.
        found2 = self._check("`0008_memory_versions.py` + `holon memory revert <version_id>`")
        self.assertEqual(1, len(found2),
                         "a multi-word command with a placeholder argument is a command probe")

    def test_an_incidental_mention_is_not_a_deliverable(self):
        """H19 says the console reaches 114 of 133 commands and names `holon/cli.py` and
        `holon config show` as EVIDENCE. Judging that row called it stale -- a false positive the
        rule's own guard caught. A row is judged only when a MIGRATION is among its probes."""
        found = self._check("`holon/cli.py` + `holon config show` + `holon kb run`")
        self.assertEqual([], found,
                         "a row with no migration probe states evidence, not a deliverable")

    def test_the_real_register_is_read(self):
        """The rule's own subject: it must run over the live TODO.md without raising."""
        from pathlib import Path
        reg = Path(lint.__file__).resolve().parents[2] / "TODO.md"
        self.assertTrue(reg.exists(), "TODO.md is the register this pack reads")
        lint.register_probes(reg)          # must not raise

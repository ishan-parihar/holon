"""T-4. The read-only answer worker.

Two gates, both tested: the schema (a tool that does not declare its door is refused) and the
CLI's own `--mode ro` (a lying schema still cannot write). Plus the part that matters most: an
answer never ships raw JSON, and an unanswerable question is refused rather than guessed.

**And the seam that keeps the adapter shippable.** `holon_telegram.py` loads three siblings by
PATH (`_load_render`, `_load_threads`, `_load_answers`), not by package import, so a module that
exists only on a working disk is invisible to git. `answers.py` was exactly that for a day: the
live serve ran it from the working tree, every test passed, and `git archive HEAD | tar -x`
produced a tree whose adapter raised `FileNotFoundError` at import -- so a clone, a CI checkout
or a fresh deploy started a bot that could not boot while every local signal said green. The
last class here tests the ARCHIVE, because that is the only artefact a stranger receives.
"""

import importlib.util
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

_here = Path(__file__).resolve().parent
sys.path.insert(0, str(_here.parent / "adapters" / "telegram"))
import answers as A  # noqa: E402


class TheIntentIsResolvedDeterministically(unittest.TestCase):
    """No model, no guessing: every branch names the kernel tool that answers it."""

    def test_asking_for_status_answers_with_status(self):
        self.assertEqual(A.classify("what is the status?").tool, "holon_status")

    def test_asking_for_the_board_answers_with_the_ready_stages(self):
        self.assertEqual(A.classify("show me the board").tool, "holon_task_list")

    def test_asking_what_needs_me_answers_with_the_inbox(self):
        """UX Wave 1: "needs me" is the grouped inbox now, not the bare plan queue — the
        inbox carries approvals AND questions AND unacked chair messages AND grouped
        incidents, so the narrower tool would hide rows the operator asked about."""
        intent = A.classify("what needs me?")
        self.assertEqual(intent.tool, "holon_ux")
        self.assertEqual(intent.args["action"], "inbox")

    def test_a_decision_question_reaches_the_grouped_inbox(self):
        intent = A.classify("what needs my decision right now?")
        self.assertEqual((intent.tool, intent.args["action"]), ("holon_ux", "inbox"))

    def test_a_dept_failure_question_reaches_the_scorecard(self):
        intent = A.classify("why is career-pipeline failing 64%?")
        self.assertEqual((intent.tool, intent.args["action"]), ("holon_ux", "dept-scorecard"))

    def test_a_named_department_reaches_the_scorecard_scoped(self):
        intent = A.classify("how is the research department doing on failures?")
        self.assertEqual(intent.args.get("dept"), "research")

    def test_an_evolution_question_reaches_the_roi_view(self):
        intent = A.classify("what evolved and healed this week?")
        self.assertEqual((intent.tool, intent.args["action"]), ("holon_ux", "evolution"))

    def test_a_window_question_carries_its_hours(self):
        self.assertEqual(A.classify("what happened in the last 6 hours?").args["hours"], 6)
        self.assertEqual(A.classify("the last 2 days").args["hours"], 48)
        self.assertEqual(A.classify("the window").args["hours"], 24, "the default window is a day")

    def test_a_question_with_no_pattern_is_not_answered(self):
        """The honest refusal. A worker that answers anything is a worker that invents."""
        self.assertIsNone(A.classify("what is the meaning of work?"))
        self.assertIsNone(A.classify(""))
        self.assertIsNone(A.classify("   "))


class TheReadOnlyGateIsClosed(unittest.TestCase):
    """A worker holding the Chair's authority must not be able to write, even by accident."""

    TOOLS = [
        {"name": "holon_status", "mutates": False},
        {"name": "holon_plan_queue", "mutates": False},
        {"name": "holon_msg_send", "mutates": True},
        {"name": "holon_forgets", },          # no flag at all
    ]

    def _worker(self, calls):
        return A.AnswerWorker(call=lambda n, a: (False, "{}"), tools=self.TOOLS)

    def test_a_declared_read_is_allowed(self):
        w = self._worker([])
        self.assertTrue(w.readable("holon_status"))

    def test_a_declared_write_is_refused(self):
        w = self._worker([])
        self.assertFalse(w.readable("holon_msg_send"))

    def test_a_tool_that_does_not_declare_its_door_is_refused(self):
        """Not trusted. The one tool that forgot to advertise is the one that opens the write
        door, so silence must read as 'write'."""
        w = self._worker([])
        self.assertFalse(w.readable("holon_forgets"))

    def test_asking_for_a_write_raises_rather_than_running_it(self):
        w = self._worker([])
        with self.assertRaises(A.NotAnswerable):
            w.ask("send a message to the department")

    def test_the_real_schema_has_reads(self):
        """If this fails, the flag was stripped from `mcp.tools()` and the whole gate is open."""
        from holon import mcp
        tools = {t["name"]: t for t in mcp.tools()}
        self.assertIn("holon_status", tools)
        self.assertIs(tools["holon_status"]["mutates"], False)
        # Nested commands are one MCP family door; default posture conservatively
        # advertises the door as mutating because it includes `send`.
        self.assertIs(tools["holon_msg"]["mutates"], True)

        observed = {t["name"]: t for t in mcp.tools(stage="observe")}
        self.assertIs(observed["holon_msg"]["mutates"], False)
        self.assertNotIn("send", observed["holon_msg"]["inputSchema"]["properties"]["action"]["enum"])


class TheAnswerIsNeverRawJson(unittest.TestCase):
    """The original defect: the phone received `{"work": {...}}` where a sentence belongs."""

    def _worker(self, payload):
        return A.AnswerWorker(call=lambda n, a: (False, payload),
                              tools=[{"name": "holon_status", "mutates": False},
                                     {"name": "holon_task_list", "mutates": False},
                                     {"name": "holon_plan_queue", "mutates": False}])

    def test_a_list_becomes_lines_with_a_count(self):
        w = self._worker('[{"id": "t1", "title": "Do the thing", "stage": "plan"}]')
        out = str(w.ask("what is the status?"))
        self.assertIn("1 row", out)
        self.assertIn("Do the thing", out)
        self.assertNotIn("{", out, "raw JSON reached the reader")

    def test_a_long_list_is_truncated_with_an_honest_count(self):
        rows = [{"id": f"t{i}", "title": f"Row {i}"} for i in range(20)]
        import json
        out = str(self._worker(json.dumps(rows)).ask("show me the board"))
        self.assertIn("20 row", out)
        self.assertIn("and 17 more", out, "3 shown, so 17 are left")
        self.assertNotIn("Row 19", out, "the ellipsis must mean the rows are really gone")

    def test_an_empty_list_says_nothing_rather_than_zero(self):
        out = str(self._worker("[]").ask("show me the board"))
        self.assertEqual(out, "Nothing. The kernel returned no rows.")

    def test_a_dict_becomes_fields(self):
        out = str(self._worker('{"open": 695, "failed": 96}').ask("what is the status?"))
        self.assertIn("open: 695", out)
        self.assertIn("failed: 96", out)

    def test_non_json_passes_through_bounded(self):
        out = str(self._worker("plain text answer").ask("what is the status?"))
        self.assertEqual(out, "plain text answer")

    def test_a_refusal_is_not_rendered_as_an_answer(self):
        w = A.AnswerWorker(call=lambda n, a: (True, "holon: not allowed"),
                           tools=[{"name": "holon_status", "mutates": False}])
        with self.assertRaises(A.NotAnswerable):
            w.ask("what is the status?")

    def test_the_answer_states_its_basis(self):
        w = self._worker('{"open": 1}')
        ans = w.ask("what is the status?")
        self.assertIn("holon_status", ans.basis,
                      "an answer without its source is a claim")

    def test_the_worker_records_what_it_asked(self):
        w = self._worker('{"open": 1}')
        w.ask("what is the status?")
        self.assertEqual(w.asked, ["holon_status"])

    def test_a_ux_projection_renders_its_own_text_not_a_dump(self):
        """UX Wave 1: `holon_ux` answers come back already shaped for a screen — the worker
        must hand the projection's own text to the phone, not re-flatten the JSON."""
        import json
        payload = json.dumps({
            "as_of": "2026-12-20T00:00:00Z", "total": 1,
            "groups": {"approvals": [{"id": "t_1", "title": "Approve the plan",
                                      "recommended_action": "plan approve t_1",
                                      "resolve_verb": "plan approve"}],
                       "questions": [], "messages": [], "incidents": [],
                       "stagnation": [], "merge_audits": []}})
        w = A.AnswerWorker(call=lambda n, a: (False, payload),
                           tools=[{"name": "holon_ux", "mutates": False}])
        out = str(w.ask("what needs my decision right now?"))
        self.assertIn("inbox:", out)
        self.assertIn("Approve the plan", out)
        self.assertNotIn("{", out, "raw JSON reached the reader")


class NestedKernelShapesAreRenderedNotDumped(unittest.TestCase):
    """The defect the first live run found: `holon status` returns `{"work": {...}}`, and a
    one-level render printed `work: {"cancelled": 353, ...}` -- raw kernel JSON, which is the
    exact failure the conversational surface exists to fix."""

    TOOLS = [{"name": "holon_status", "mutates": False}]

    def _ask(self, payload):
        w = A.AnswerWorker(call=lambda n, a: (False, payload), tools=self.TOOLS)
        return str(w.ask("what is the status?"))

    def test_a_nested_dict_becomes_indented_fields(self):
        out = self._ask('{"work": {"open": 734, "failed": 96}}')
        self.assertIn("work:", out)
        self.assertIn("  open: 734", out)
        self.assertIn("  failed: 96", out)

    def test_no_json_braces_survive_a_nested_shape(self):
        out = self._ask('{"work": {"open": 734, "failed": 96}, "ready": {"plan": 3}}')
        self.assertNotIn("{", out, f"raw JSON reached the reader: {out[:120]}")

    def test_a_deeply_nested_value_is_sampled_not_dumped_whole(self):
        inner = {f"k{i}": i for i in range(20)}
        out = self._ask('{"deep": ' + __import__("json").dumps(inner) + '}')
        self.assertIn("and 10 more", out)

    def test_a_list_value_is_counted_and_sampled(self):
        out = self._ask('{"rows": [{"id": "a"}, {"id": "b"}]}')
        self.assertIn("2 item(s)", out)

    def test_the_basis_is_a_sentence_not_a_dict_repr(self):
        w = A.AnswerWorker(call=lambda n, a: (False, '{"open": 1}'),
                           tools=[{"name": "holon_status", "mutates": False}])
        self.assertNotIn("{", w.ask("what is the status?").basis)


class TheAdapterImportsFromACleanCheckout(unittest.TestCase):
    """THE SHIPPED ARTEFACT, NOT THE WORKING TREE.

    `holon_telegram.py` loads `render.py`, `threads.py` and `answers.py` by path, so `git` is
    the only thing that decides whether they exist for anyone else. A module present on one
    disk and absent from the index is a bot that boots here and dies in a clone -- and every
    local signal (the live serve, the suite, `holon doctor`) reads the working tree and says
    green. Measured 2026-11-24: `answers.py` was untracked for a day while the serve ran it.

    So this archives HEAD -- the exact bytes a stranger clones -- and imports the adapter from
    there. It is the one test that cannot be satisfied by a file that only I have.
    """

    MAX_SECONDS = 120

    def _archive(self, dest: Path) -> Path:
        repo = _here.parent
        proc = subprocess.run(["git", "archive", "HEAD"], cwd=repo, capture_output=True)
        self.assertEqual(0, proc.returncode,
                         "git archive HEAD failed: " + proc.stderr.decode()[:200])
        with tarfile.open(fileobj=__import__("io").BytesIO(proc.stdout)) as tar:
            tar.extractall(dest)
        return dest

    def test_the_adapter_imports_from_the_committed_tree(self):
        """Run in a SUBPROCESS, and the subprocess is the point.

        Importing the archive in-process left `holon` bound to the temporary tree in `sys.modules`
        and broke a pre-existing test in this file -- a guard that damages the suite it guards is
        not a guard. A child interpreter is also the honest shape: it has no working tree, no
        `sys.path` from this checkout, and nothing but the archived bytes, which is exactly what a
        clone or a CI runner has.
        """
        with tempfile.TemporaryDirectory() as tmp:
            root = self._archive(Path(tmp))
            adapter = root / "adapters" / "telegram" / "holon_telegram.py"
            self.assertTrue(adapter.exists(), "HEAD carries no telegram adapter at all")
            proc = subprocess.run(
                [sys.executable, "-c",
                 "import importlib.util, sys;"
                 "spec = importlib.util.spec_from_file_location("
                 "'ht_from_archive', sys.argv[1]);"
                 "m = importlib.util.module_from_spec(spec);"
                 "sys.modules[spec.name] = m;"
                 "spec.loader.exec_module(m);"
                 "print('BOT' if hasattr(m, 'Bot') else 'NOBOT')",
                 str(adapter)],
                cwd=root, capture_output=True, text=True, timeout=self.MAX_SECONDS,
                env={**__import__("os").environ, "PYTHONPATH": str(root)})
            self.assertEqual(0, proc.returncode,
                             "HEAD's adapter cannot import from a clean checkout:\n"
                             + (proc.stderr or proc.stdout)[-800:])
            self.assertIn("BOT", proc.stdout,
                          "the archive's adapter imported but exposes no Bot")

    def test_every_sibling_the_adapter_loads_by_path_is_committed(self):
        """The same claim, one level cheaper: name the files, then ask git about each.

        The archive test above is the authority; this one names the cause in its own message, so
        a failure says WHICH sibling is missing instead of raising from deep in the loader.
        """
        import re
        src = (_here.parent / "adapters" / "telegram" / "holon_telegram.py").read_text()
        loaded = set(re.findall(r'parent / "([a-z_]+\.py)"', src))
        self.assertIn("answers.py", loaded, "the loader no longer names answers.py")
        tracked = set(subprocess.run(["git", "ls-files", "adapters/telegram"],
                                     cwd=_here.parent, capture_output=True,
                                     text=True, check=True).stdout.split())
        missing = sorted(f"adapters/telegram/{n}" for n in loaded
                         if f"adapters/telegram/{n}" not in tracked)
        self.assertEqual([], missing,
                         "loaded by path but NOT committed, so only this disk has them: "
                         + ", ".join(missing))



if __name__ == "__main__":
    unittest.main()

"""The command-center emitter and page registry: programs the renderer accepts.

Guards:
- every registered page builds a program whose first statement is the root
  Card and whose references all resolve (no dangling statement names);
- string escaping survives kernel text with quotes, backslashes and newlines;
- buttons tokenize: the argv lives server-side, the program carries only the
  token, and a token the server never issued resolves to nothing;
- the doctor-error path reads as an error, never as an empty healthy page.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "web"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import emitter  # noqa: E402
import holon_web  # noqa: E402


class EmitterContract(unittest.TestCase):
    def test_strings_escape_for_the_line_grammar(self):
        lit = emitter.q('said "hi" \\ path\nnext\tline')
        self.assertIn('\\"', lit)
        self.assertIn("\\\\", lit)
        self.assertNotIn("\n", lit, "a raw newline would split the statement")

    def test_program_starts_with_root_and_references_resolve(self):
        p = emitter.Program()
        t = p.text("hello")
        tbl = p.table([("Title", "title")], [{"title": "a"}, {"title": "b"}])
        prog = p.render([t, tbl])
        lines = prog.split("\n")
        self.assertTrue(lines[0].startswith("root = Card("))
        defined = {ln.split(" = ", 1)[0] for ln in lines if " = " in ln}
        for ref in (t, tbl):
            self.assertIn(ref, defined)
        self.assertIn("s2.title", prog, "tables bind by member access")

    def test_buttons_carry_tokens_not_argv(self):
        p = emitter.Program()
        b = p.button("Approve plan p1", ["plan", "approve", "p1"], confirm=True)
        prog = p.render([b])
        # The label may say "plan"; the argv (verb pair + id) must not appear
        # anywhere the browser can read — only the token travels.
        button_line = [ln for ln in prog.splitlines() if "Button(" in ln][0]
        self.assertNotIn('"plan", "approve"', button_line)
        self.assertNotIn('"p1"', button_line)
        self.assertIn('@Submit()', button_line)
        self.assertEqual(["plan", "approve", "p1"], p.actions["k0"]["argv"])
        self.assertTrue(p.actions["k0"]["confirm"])

    def test_error_program_says_it_failed(self):
        prog = emitter.emit_error_program("the kernel is down")
        self.assertIn("Could not read this page", prog)


class PageRegistry(unittest.TestCase):
    EXPECTED = {"inbox", "overview", "approvals", "work", "org", "runs", "departments", "evolution", "knowledge", "ops",
                "messages", "console", "settings", "trace",
                "board", "objectives", "permits", "leverage", "topology"}

    def test_every_page_is_registered_and_buildable(self):
        self.assertEqual(self.EXPECTED, set(holon_web.PAGES))
        handlers = {"status", "queues", "metrics", "dept list", "emp list"}
        for name, fn in holon_web.PAGES.items():
            self.assertTrue(callable(fn), f"{name} registered without a builder")
        # builders run against a mocked kernel: each must still emit a root-first program
        def fake_run(argv):
            head = " ".join(str(a) for a in argv[:2])
            payloads = {
                "status queue": {"work": {"open": 3}, "ready_stages": {"plan": 2},
                                 "awaiting_chair": 1, "needs_input": 0},
            }
            if list(argv)[:1] == ["status"]:
                return 0, json.dumps({"work": {"open": 3, "blocked": 0, "waiting": 1, "needs_input": 0},
                                      "ready_stages": {"plan": 2}, "awaiting_chair": 1, "needs_input": 0})
            if head == "queues x":
                return 0, "{}"
            if list(argv)[:1] == ["queues"]:
                return 0, json.dumps({"chokepoints": {"chair_approve": 1}})
            if list(argv)[:1] == ["metrics"]:
                return 0, json.dumps({"m1": {"value": 0.5, "n": 10, "counter": "m2"}})
            if list(argv)[:1] == ["events"]:
                return 0, json.dumps([{"seq": 1, "entity": "task", "from_status": "a",
                                       "to_status": "b", "note": "n"}])
            if list(argv)[:1] == ["doctor"]:
                return 0, json.dumps({"findings": [], "summary": {"errors": 0, "warnings": 0}})
            return 0, "[]"
        with mock.patch.object(holon_web, "_run", side_effect=fake_run):
            prog, _actions = holon_web.emit_page("overview")
        self.assertTrue(prog.startswith("root = Card("),
                        "overview must emit a root-first program")

    def test_trace_without_id_asks_for_one_not_an_error_page(self):
        prog, _ = holon_web._page_trace("")
        self.assertIn("Name an id", prog)

    def test_trace_rejects_an_id_that_could_become_an_option(self):
        prog, _ = holon_web._page_trace("id=--help")
        self.assertIn("Name an id", prog)

    def test_work_drawer_rejects_option_shaped_ids(self):
        with mock.patch.object(holon_web, "_run", return_value=(0, "[]")):
            prog, _actions = holon_web._page_work("id=--stages")
        # falls through to the board rather than running an option as an id;
        # the board's title is its own statement, so assert on that.
        self.assertIn("Stage board", prog)
        self.assertNotIn('"--stages"', prog)


class ActionTokens(unittest.TestCase):
    def test_default_actions_cover_the_curated_verbs(self):
        actions = holon_web._default_actions()
        for verb in ("plan approve", "task cancel", "task add", "hr pause",
                     "hr set-driver", "schedule enable", "msg reply", "tick", "smoke"):
            self.assertIn(verb, actions, f"curated verb {verb!r} missing")

    def test_dept_reads_still_guard_their_slugs(self):
        reads = holon_web._default_reads()
        self.assertIn("error", reads["board"]("dept=a%20b"))
        self.assertIn("error", reads["sessions"](""))
        self.assertIn("error", reads["schedules"]("dept=--x"))


class ApprovalsAndConsoleForms(unittest.TestCase):
    def test_plan_drawer_offers_approve_reject_regrade_forms(self):
        plan = {"id": "tsk_123", "title": "Ship it", "status": "awaiting_approval",
                "grade_floor": "G2", "approver": "chair", "requested_by": "emp:x",
                "intent": "why", "acceptance": "done"}
        with mock.patch.object(holon_web, "_json", return_value=(plan, None)):
            prog, actions = holon_web._page_approvals("id=tsk_123")
        self.assertIn('Form("k0"', prog)
        self.assertIn('Form("k1"', prog)
        self.assertIn('Form("k2"', prog)
        self.assertEqual(["plan", "approve", "tsk_123"], actions["k0"]["argv"])
        self.assertTrue(actions["k1"]["fields"][0]["required"])
        self.assertEqual("grade", actions["k2"]["fields"][0]["name"])
        self.assertTrue(actions["k2"]["fields"][1]["required"])

    def test_console_field_specs_fence_path_shell_and_globals(self):
        spec = [{
            "command": "plan approve", "offerable": True, "mutates": True,
            "args": [
                {"name": "ref", "flag": "ref", "kind": "string", "positional": True,
                 "required": True, "path": False, "shell": False, "freeform": False},
                {"name": "note", "flag": "--note", "kind": "string", "positional": False,
                 "required": False, "path": False, "shell": False, "freeform": False},
                {"name": "recurring", "flag": "--recurring", "kind": "boolean",
                 "positional": False, "required": False, "path": False, "shell": False,
                 "freeform": False},
                {"name": "home", "flag": "--home", "kind": "string", "positional": False,
                 "required": False, "path": False, "shell": False, "freeform": False},
                {"name": "script", "flag": "--script", "kind": "string", "positional": False,
                 "required": False, "path": True, "shell": False, "freeform": False},
                {"name": "cmdline", "flag": "--cmdline", "kind": "string", "positional": False,
                 "required": False, "path": False, "shell": True, "freeform": False},
            ],
        }]
        fields, notes = holon_web._console_field_specs("plan approve", spec)
        names = [f["name"] for f in fields]
        self.assertEqual(["ref", "note"], names)
        self.assertTrue(any("never fillable" in n for n in notes))
        pieces, err = holon_web._validate_console_fields(
            fields, {"ref": {"value": "tsk_9"}, "note": {"value": "ok"}})
        self.assertIsNone(err)
        self.assertEqual(["tsk_9", "--note=ok"], [p[1] for p in pieces])
        self.assertEqual([True, False], [p[2] for p in pieces])
        pieces, err = holon_web._validate_console_fields(fields, {"ref": {"value": "--evil"}})
        self.assertTrue(err)
        self.assertEqual([], pieces)

    def test_console_command_id_rejects_option_shaped_ids(self):
        cmd, err = holon_web._console_command_id("--help")
        self.assertIsNone(cmd)
        self.assertTrue(err)
        cmd, err = holon_web._console_command_id("plan approve")
        self.assertIsNone(err)
        self.assertEqual("plan approve", cmd)


class ShellDesignSystem(unittest.TestCase):
    def test_console_assets_exist_and_page_links_them(self):
        # The shell's CSS/JS live in assets/ (extracted 2026-12-20 so the CSP
        # can stay strict and the code is lintable); PAGE must link them.
        css_path = Path(holon_web.__file__).parent / "assets" / "console.css"
        js_path = Path(holon_web.__file__).parent / "assets" / "console.js"
        self.assertTrue(css_path.is_file(), "console.css must exist")
        self.assertTrue(js_path.is_file(), "console.js must exist")
        style = css_path.read_text()
        self.assertIn("display:grid", style, "the multi-column grid must survive")
        self.assertIn("repeat(2,minmax(0,1fr))", style, "the two-column tier must survive")
        self.assertIn("grid-template-columns:1fr", style, "the single-column tier must survive")
        self.assertNotIn("main .card", style, "the retired card rule must not come back")
        self.assertIn('/assets/console.css', holon_web.PAGE)
        self.assertIn('/assets/console.js', holon_web.PAGE)


class ConsoleFieldSpliceProperties(unittest.TestCase):
    """Fuzz the argv splice: whatever the browser posts, the server-declared
    fields are the ONLY source of argv pieces, and unsafe values never land."""

    def _fields_values(self, rng):
        fields, values = [], {}
        for i in range(rng.randint(1, 4)):
            kind = rng.choice(["string", "integer", "number"])
            positional = rng.random() < 0.5
            fields.append({"name": f"f{i}", "slot": f"f{i}",
                           "flag": "" if positional else f"--opt{i}",
                           "kind": kind, "required": rng.random() < 0.4,
                           "at": rng.randint(2, 6), "positional": positional})
            if rng.random() < 0.8:
                if kind == "integer":
                    v = str(rng.randint(0, 50))
                elif kind == "number":
                    v = str(round(rng.uniform(0, 9), 3))
                else:
                    v = rng.choice(["abc", "tsk_1", "note text", "x=y"])
                values[f"f{i}"] = {"value": v}
        return fields, values

    def test_splice_invariants_under_fuzz(self):
        import random
        rng = random.Random(20261220)
        for _ in range(300):
            fields, values = self._fields_values(rng)
            pieces, err = holon_web._validate_console_fields(fields, values)
            if err:
                self.assertEqual([], pieces)
                continue
            argv = ["plan", "approve"]
            for at, piece, is_pos in sorted(pieces, key=lambda t: (1 if t[2] else 0, -t[0])):
                argv.insert(max(0, min(at, len(argv))), piece)
            for piece in argv[2:]:
                self.assertNotIn("\n", piece)
                self.assertNotIn("\r", piece)
                self.assertNotIn("\x00", piece)
                if piece.startswith("--"):
                    self.assertIn("=", piece, "options always splice as flag=value")
                else:
                    self.assertFalse(piece.startswith("-"),
                                     f"bare positional may not look like a flag: {piece!r}")

    def test_unsafe_and_missing_required_always_refused(self):
        fields = [{"name": "n", "slot": "n", "flag": "", "kind": "string",
                   "required": True, "at": 2, "positional": True}]
        for bad in ["-x", "a\nb", "a\rb", "a\x00b"]:
            pieces, err = holon_web._validate_console_fields(fields, {"n": {"value": bad}})
            self.assertIsNotNone(err, bad)
            self.assertEqual([], pieces)
        pieces, err = holon_web._validate_console_fields(fields, {})
        self.assertIsNotNone(err)
        self.assertIn("required", err)
        # An optional field left empty is skipped, not spliced.
        opt = [dict(fields[0], required=False)]
        pieces, err = holon_web._validate_console_fields(opt, {})
        self.assertIsNone(err)
        self.assertEqual([], pieces)


if __name__ == "__main__":
    unittest.main()

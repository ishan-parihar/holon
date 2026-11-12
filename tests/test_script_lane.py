"""The script lane for ONE-OFF work: `holon task script`, and a decompose child's `lane: script`.

The audit finding this guards: the token-less path was Chair-only, while the body-waking path was
open to any planner. A department could wake a body on every firing of a job it wrote itself, and
could not run a command for free.

BYLAWS §10: the organization uses the cheapest lane that does the job reliably. `script` is free
(the kernel runs the command; no body, no tokens), `fast` is one body, `full` is two to six. The
command is code that runs unattended, so the command IS the plan and the APPROVAL is a real one.
"""

import contextlib
import io
import json

from holon import cli
from holon.execution.service import Kernel
from tests.helpers import JD, KernelCase

# a job the kernel would otherwise wake a body for: no novelty floor, no sampling
FREE = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"


class ScriptWorkCase(KernelCase):
    config = FREE

    def setUp(self):
        super().setUp()
        self.workdir = self.tmp / "work"
        self.workdir.mkdir(exist_ok=True)
        (self.workdir / "in.txt").write_text("one\ntwo\nthree\n")

    def script_work(self, title="Count the inbox", command="wc -l < in.txt", **kw):
        kw.setdefault("dept", "eng")
        kw.setdefault("workdir", str(self.workdir))
        kw.setdefault("author", "emp:" + self.hod)
        return self.k.add_script_work(title, "count the lines", command, **kw)


class OneOffScriptWork(ScriptWorkCase):
    def test_the_kernel_runs_the_command_with_no_body(self):
        """The whole point: no run records any tokens, because no body ran."""
        r = self.script_work()
        self.k.work.decide(r["approval"]["id"], "approve", "counting is fine")
        out = self.k.tick(foreground=True)
        self.assertTrue([f for f in out["fired"] if f.get("script")],
                        "the heartbeat ran the script without a body")
        node = self.k.work.latest(r["work"]["id"], "execute")
        self.assertIsNotNone(node, "the execute stage exists")
        result = self.k.work.output(node["id"])
        self.assertEqual(result["body"]["outcome"], "success", result.get("documentation", "")[-300:])
        self.assertIn("3", result.get("documentation", ""), "the command's real output is the result")
        spent = self.k.wconn.execute(
            "SELECT count(*) FROM runs WHERE tokens_in IS NOT NULL OR tokens_out IS NOT NULL").fetchone()[0]
        self.assertEqual(spent, 0, "no body ran, so nothing was spent")

    def test_the_command_needs_an_approval_before_it_runs(self):
        """A command that runs unattended is code: it is approved by a person, not by the kernel."""
        r = self.script_work()
        a = r["approval"]
        self.assertIsNotNone(a, "an approval is pending")
        self.assertEqual(a["status"], "ready")
        self.assertIn(r["approver"], ("chair", "emp:" + self.hod), r["approver"])
        self.assertIsNone(self.k.work.latest(r["work"]["id"], "execute"),
                          "nothing runs before the approver decides")
        out = self.k.tick(foreground=True)
        self.assertFalse([f for f in out["fired"] if f.get("script")],
                         "the heartbeat refuses to run an unapproved command")

    def test_a_script_work_without_a_command_is_refused(self):
        """The cheapest lane is still the most governed: a command is required."""
        with self.assertRaises(ValueError) as ctx:
            self.k.add_script_work("do the thing", "do the thing", "", dept="eng")
        self.assertIn("needs a command", str(ctx.exception))

    def test_the_grade_floor_names_the_unattended_command(self):
        """The approver reads WHY it is graded as it is: it runs unattended, and the cost is stated."""
        r = self.script_work()
        self.assertGreaterEqual(r["grade"], 2, "a script work is at least G2")
        plan = self.k.work.latest(r["work"]["id"], "plan")
        self.assertEqual(plan["grade_floor"], r["grade"])
        reasons = json.loads(plan["grade_reasons"] or "[]")
        self.assertTrue(any("unattended" in x for x in reasons), reasons)
        body = self.k.work.output(plan["id"])["body"]
        self.assertEqual(body["command"], "wc -l < in.txt")
        self.assertEqual(body["lane"], "script")

    def test_a_command_whose_words_reach_outside_is_floored(self):
        """Outside-reach has two witnesses, and the command's own words are the cheap one."""
        r = self.script_work(title="Email the digest", command="mail -s digest ops@example.com")
        self.assertEqual(r["grade"], 3, r["reasons"])
        self.assertTrue(any("outside-reach verb" in x for x in r["reasons"]), r["reasons"])

    def test_a_declared_write_outside_the_reach_is_floored(self):
        """The author declares what the command touches, and the floor prices what they claimed."""
        self.k.config["scope"]["roots"] = [str(self.workdir)]
        r = self.script_work(writes=["/etc/hosts"])
        self.assertEqual(r["grade"], 3, r["reasons"])
        self.assertTrue(any("writes outside" in x for x in r["reasons"]), r["reasons"])

    def test_no_workdir_is_named_in_the_reasons(self):
        """A promise the instance cannot keep is named in the reasons (the `--deliver` pattern, §10)."""
        r = self.script_work(workdir=None)
        self.assertTrue(any("no workdir" in x for x in r["reasons"]), r["reasons"])


class ScriptChildOfADecomposition(ScriptWorkCase):
    """The contract declares `command` on a work item (`WORK_ITEM`), so a decompose child may ask for
    the token-less lane. It used to raise — `_add_work` refuses a script work on the ordinary
    expansion path — so the one declared way to ask for a script killed the whole approval."""

    def test_a_script_child_runs_for_free_and_does_not_kill_the_approval(self):
        parent = self.k.work.add_work("Objective: count things", "count things", dept=None, source="chair",
                                      requested_by="chair")
        c = self.k.claim("plan", self.ceo)
        self.assertIsNotNone(c, "the plan stage is claimable")
        out = self.k.submit(c.run["id"], {
            "kind": "decompose", "rationale": "the count is a command; the rest needs a body",
            "children": [{"title": "Count the inbox", "intent": "count the lines", "lane": "script",
                          "command": "wc -l < in.txt", "dept": "eng"},
                         {"title": "Explain the count", "intent": "explain the lines", "dept": "eng"}]})
        out = self.k.approve(out["approval"]["id"])
        self.assertEqual(len(out["children"]), 2, "the decompose landed without raising")
        child = self.k.work.get(out["children"][0])
        self.assertEqual(child["lane"], "script")
        self.assertEqual(child["status"], "open")
        self.assertIsNotNone(self.k.work.latest(child["id"], "execute"),
                             "the command runs without a body to plan or approve it again")
        tick = self.k.tick(foreground=True)
        self.assertTrue([f for f in tick["fired"] if f.get("script")], tick["fired"])

    def test_the_approver_sees_the_command_it_is_approving(self):
        """An approver who cannot see the command is not approving it.

        The decompose's children live in the plan body, and the approve stage's context renders
        that body — so a script child's command reaches the person who says yes. This is the one
        question the token-less lane cannot leave open: the command runs unattended, with no body
        to read it again.
        """
        from holon.capabilities.context import compile_context
        parent = self.k.work.add_work("Objective: count things", "count things", dept=None, source="chair",
                                      requested_by="chair")
        c = self.k.claim("plan", self.ceo)
        out = self.k.submit(c.run["id"], {
            "kind": "decompose", "rationale": "the count is a command; the rest needs a body",
            "children": [{"title": "Count the inbox", "intent": "count the lines", "lane": "script",
                          "command": "wc -l < in.txt", "dept": "eng"},
                         {"title": "Explain the count", "intent": "explain the lines", "dept": "eng"}]})
        ap = out["approval"]
        md, _ = compile_context(self.k.home, self.k.work, self.k.memory, ap["id"],
                                budget=int(self.k.config["context"]["budget_chars"]),
                                recall_floor=int(self.k.config["context"]["recall_floor_chars"]),
                                employee=None, predecessors=None, extra=[])
        self.assertIn("wc -l < in.txt", md,
                      "the approver's brief does not carry the command it is approving")
        self.assertIn("script", md, "the approver's brief does not say which lane the child runs in")

        spent = self.k.wconn.execute(
            "SELECT count(*) FROM runs WHERE tokens_in IS NOT NULL OR tokens_out IS NOT NULL").fetchone()[0]
        self.assertEqual(spent, 0, "the script child woke no body either")


class ScriptOnTheCommandLine(ScriptWorkCase):
    def test_the_command_files_a_script_work_and_names_the_approver(self):
        """The surface a department actually reaches: `holon task script --command ...`."""
        with contextlib.redirect_stdout(buf := io.StringIO()):
            rc = cli.main(["--home", str(self.home.root), "task", "script", "Count the inbox",
                           "--intent", "count the lines", "--command", "wc -l < in.txt",
                           "--dept", "eng", "--workdir", str(self.workdir)])
        self.assertEqual(rc, 0, buf.getvalue())
        out = buf.getvalue()
        self.assertIn("lane: script", out)
        self.assertIn("no body is woken", out)
        self.assertIn("awaiting approval", out)
        work = [w for w in self.k.work.list(kind="work") if w["title"] == "Count the inbox"]
        self.assertEqual(len(work), 1, out)
        self.assertEqual(work[0]["lane"], "script")
        self.assertIsNotNone(self.k.work.pending_approval(work[0]["id"]), "it waits for a person")

    def test_the_command_refuses_without_a_command(self):
        with contextlib.redirect_stderr(buf := io.StringIO()):
            with contextlib.redirect_stdout(io.StringIO()):
                rc = cli.main(["--home", str(self.home.root), "task", "script", "x", "--intent", "y",
                               "--dept", "eng"])
        self.assertEqual(rc, 1)
        self.assertIn("command", buf.getvalue())

    def test_the_command_reaches_an_employee_but_carries_no_intake_key(self):
        """The fence is derived from the actor class (mcp.agent_commands), so the command is reachable
        by a department. An intake key is a key that only FILES work — it must not be able to author a
        command that runs unattended, so the command declares no `--intake-key` at all."""
        from holon.mcp import agent_commands
        self.assertIn("task script", [" ".join(c) for c in agent_commands()])
        cmd = next(c for c in cli.REGISTRY if c.path == ("task", "script"))
        flags = [a[0][-1] for a in cmd.args if a and isinstance(a[0], tuple) and a[0]]
        self.assertNotIn("--intake-key", flags, "an intake key files work; it does not author commands")
        add = next(c for c in cli.REGISTRY if c.path == ("task", "add"))
        add_flags = [a[0][-1] for a in add.args if a and isinstance(a[0], tuple) and a[0]]
        self.assertIn("--intake-key", add_flags, "the filing surface is where an intake key belongs")


class NobodyApprovesTheirOwnCommand(KernelCase):
    """The kernel's rule, in the one place a command could have broken it.

    `resolve_approver` compares the author against the employee id. The plan body stores a BARE
    id ("emp_01…"); a CLI's principal actor is PREFIXED ("emp:emp_01…"). Comparing the strings
    meant the prefixed form never matched — so the rule "nobody approves their own plan" quietly
    stopped applying to every path that passed a principal, and `holon task script` is one.
    """

    config = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"

    def setUp(self):
        super().setUp()
        o = self.k.org
        o.create_dept("ops", "Operations", "Run things")
        self.head = o.hire(name="Lu", title="Head of Ops", dept="ops", job_description=JD, roles=["head"],
                           driver="fake", reason="r", status="active")["id"]
        o.set_authority(f"emp:{self.head}", "*", 2, "the head approves up to G2")

    def test_the_author_is_never_the_approver_whichever_way_the_author_is_named(self):
        work = {"dept_id": self.k.org.dept("ops")["id"], "task_class": None}
        for grade in (0, 1, 2):
            for author in (self.head, f"emp:{self.head}"):
                approver = self.k.org.resolve_approver(work, grade, author)
                self.assertNotEqual(approver, f"emp:{self.head}",
                                     f"the author approved their own work (grade {grade}, "
                                     f"author {author!r})")

    def test_a_department_head_cannot_approve_their_own_command(self):
        """End to end: the head files the script work, and the approver is not the head."""
        self.k.actor = f"emp:{self.head}"
        out = self.k.add_script_work("Rotate the logs", "rotate the logs", "echo hi > hi.txt",
                                      dept="ops", workdir=str(self.tmp / "work"))
        self.assertNotEqual(out["approver"], f"emp:{self.head}",
                             "a command that runs unattended was approved by its own author")

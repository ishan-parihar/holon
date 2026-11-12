"""The cadence rule: a job that fires often buys a body on every firing.

The audit finding this guards: the refusal lived inside the `lane is None` branch, so **naming the
lane skipped it**. With the decision model off (the default), a `*/5` job asked for as `full` was
accepted with no reason and no model — 288 bodies a day, unattended, ~173K input tokens each.

BYLAWS §10: the organization uses the cheapest lane that does the job reliably, and a lane that
repeats is a recurring job. A body is never bought on every firing of a frequent cron unless
something has said a body is needed.
"""

from tests.helpers import KernelCase

# no novelty floor, no sampling: these tests are about the lane, not about grading
FREE = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"
OFTEN = "*/5 * * * *"   # 288 firings a day


class CadenceCase(KernelCase):
    config = FREE

    def operation(self, title="Digest", **kw):
        kw.setdefault("dept", "eng")
        kw.setdefault("cron", OFTEN)
        kw.setdefault("workdir", str(self.tmp / "work"))
        return self.k.add_operation(title, kw.pop("intent", "Summarise the inbox"), **kw)

    def body_of(self, a):
        """The operation's standing plan: the body carries its lane, its command and its grade reasons."""
        p = self.k.work.plan_for_approval(a["id"])
        return p["output"]["body"]

    def reasons_of(self, a):
        import json
        p = self.k.work.plan_for_approval(a["id"])
        return json.loads(p["grade_reasons"] or "[]")


class NamingTheLaneDoesNotSkipTheCadence(CadenceCase):
    """The hole: the refusal was in the `lane is None` branch only."""

    def test_a_named_full_lane_at_a_frequent_cron_is_refused(self):
        """No decision model, no reason, a body on every one of 288 firings: refused."""
        with self.assertRaises(ValueError) as ctx:
            self.operation("Rotate the logs", lane="full")
        self.assertIn("times a day", str(ctx.exception))
        self.assertIn("--why", str(ctx.exception), "the message names the escape")

    def test_a_named_fast_lane_at_a_frequent_cron_is_refused(self):
        """A fast lane is one body a firing, which is the same arithmetic."""
        with self.assertRaises(ValueError) as ctx:
            self.operation("Rotate the logs", lane="fast")
        self.assertIn("a fast lane would dispatch a body on every firing", str(ctx.exception))

    def test_the_unnamed_lane_is_still_refused(self):
        """The path that already worked must keep working, with the same words."""
        with self.assertRaises(ValueError) as ctx:
            self.operation("Rotate the logs")
        self.assertIn("a full lane would dispatch a body on every firing", str(ctx.exception))

    def test_why_is_the_escape_the_message_always_named(self):
        """The message has always said `--why`; before this it did not work. Now it does."""
        a = self.operation("Rotate the logs", lane="full", why="the logs must be rotated in order")
        self.assertEqual(self.body_of(a)["lane"], "full")
        self.assertTrue(any("in order" in n for n in self.reasons_of(a)), self.reasons_of(a))

    def test_a_frequent_cron_with_a_command_is_a_script_and_is_accepted(self):
        """The cheap lane is the answer, and it is never refused."""
        a = self.operation("Rotate the logs", command="echo rotated > rotated.txt")
        self.assertEqual(self.body_of(a)["lane"], "script")

    def test_an_occasional_job_is_never_refused(self):
        """The rule is about the arithmetic, not about a ban."""
        a = self.operation("Rotate the logs", cron="0 7 * * *", lane="full")
        self.assertEqual(self.body_of(a)["lane"], "full")

    def test_a_command_worth_naming_is_not_refused_for_its_words(self):
        """`--why` covers a command that reaches outside, and it is recorded."""
        a = self.operation("Email the digest", lane="full", why="the digest goes to the team by email")
        self.assertEqual(self.body_of(a)["lane"], "full")
        self.assertTrue(any("by email" in n for n in self.reasons_of(a)), self.reasons_of(a))

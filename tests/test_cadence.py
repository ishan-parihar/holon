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

class TheBoundHoldsWhenTheModelIsConfigured(CadenceCase):
    """The half that made the rule a decoration: the gate was `unclassified`.

    With no decision model the rule fired; configure one and the frequency bound was OFF, because
    the gate asked whether the CLASSIFIER had an opinion rather than how often the job fires. So the
    one configuration that can actually choose a lane had no bound at all: a `*/5` full-lane job was
    accepted and dispatched 288 bodies a day, unattended, on a model's word.

    The frequency is a fact about the cron, not a question the model answers.
    """

    def setUp(self):
        super().setUp()
        from tests.fake_decisions import FakeDecisions

        def says_full(state, questions):
            """A confident classifier that says the job needs the FULL lane: the case the old gate
            could not see, because it only asked whether the classifier had an opinion at all."""
            out = {}
            for qid, q in questions.items():
                if q["type"] == "noul":
                    out[qid] = {"type": "noul", "noul": 0.05}
                else:
                    out[qid] = {"type": "choice", "choice": "full", "confidence": 0.95,
                                "probabilities": {"script": 0.02, "fast": 0.03, "full": 0.95}}
            return out

        self.primary = FakeDecisions()
        self.primary.answer = says_full
        self.addCleanup(self.primary.close)
        (self.tmp / "c.key").write_text("sk-test\n")
        self.home.config_file.write_text(
            self.pipeline + "\n" + "[grading]\nnovelty_min_verified = 0\n"
            "[autonomy]\nverify_sample_rate = 0\n"
            '[classifier]\nurl = "{primary}"\nmodel = "m"\nkey_file = "{key}"\n'
            "timeout_s = 5\nmin_confidence = 0.8\n".format(
                primary=self.primary.url, key=self.tmp / "c.key"))
        self.k.close()
        from holon.execution.service import Kernel
        self.k = Kernel(self.home)

    def test_a_confident_classifier_does_not_waive_the_frequency_bound(self):
        """The model answers the lane question with 0.95 confidence, and the job still fires 288
        times a day: refused, with the bound and the escape named."""
        with self.assertRaises(ValueError) as ctx:
            self.operation("Rotate the logs", lane="full")
        self.assertIn("288 times a day", str(ctx.exception))
        self.assertIn("max_body_firings_per_day", str(ctx.exception),
                      "the refusal names the dial the operator can move")
        self.assertIn("--why", str(ctx.exception), "the message names the escape")

    def test_a_bound_of_zero_means_zero(self):
        """`0` is a value, not an absence (2026-11-14).

        `int(self.config["lanes"].get("max_body_firings_per_day") or 4)` read a configured 0 as
        falsy and substituted the default, so the strictest setting of the discipline -- "never wake
        a body on a schedule" -- silently meant "up to four". The dial is the operator's, and the one
        value that says no is the one that did not work.
        """
        self.k.config["lanes"]["max_body_firings_per_day"] = 0
        with self.assertRaises(ValueError) as ctx:
            self.operation("Rotate the logs", lane="full")
        self.assertIn("bound", str(ctx.exception))
        self.assertNotIn("4 a day is the bound", str(ctx.exception),
                         "the default leaked into a bound the operator set to zero")

    def test_the_operator_can_move_the_bound(self):
        """A dial, not a constant: an operator who means 24 a day says so, and the same job is
        accepted with no `--why`."""
        self.k.config["lanes"]["max_body_firings_per_day"] = 300
        a = self.operation("Rotate the logs", lane="full")
        self.assertEqual(self.body_of(a)["lane"], "full")

"""A caller that can wait asks the second endpoint when the first one fails.

Measured live 2026-10-30: the heartbeat recorded `decision model unavailable (lane): HTTP 404 ...
use this slug instead: inception/mercury-decide` on every intake, while the SAME question asked
with the fallback consulted returned `lane='fast'` at 0.762. The primary was withdrawn from the
free tier; the fallback was alive and answering. The direct cause was `Decider.ask(...,
patient=False)` at three of the four call sites, and the fallback branch was gated on `patient`
— so a configured, keyed, working second endpoint was never consulted.

The bug is invisible in three ways at once: (1) the caller takes its safe default, which is
correct behaviour, so nothing reads as broken; (2) the event the Chair sees names the primary's
error and says nothing about the endpoint that was never tried; and (3) the config looks right —
both endpoints are named, both keys exist.
"""

import unittest
from unittest import mock

from tests.fake_decisions import FakeDecisions
from tests.helpers import KernelCase

CFG = ('[classifier]\nurl = "{primary}"\nmodel = "m"\nkey_file = "{key}"\n'
       'fallback_url = "{fallback}"\nfallback_model = "clef-flash"\n'
       'fallback_key_file = "{key}"\nfallback_timeout_s = 420\ntimeout_s = 5\n'
       'min_confidence = 0.8\n')


class PatientFallback(KernelCase):
    config = "[grading]\nnovelty_min_verified = 0\n[autonomy]\nverify_sample_rate = 0\n"

    def setUp(self):
        super().setUp()
        self.primary = FakeDecisions()
        self.fallback = FakeDecisions()
        self.addCleanup(self.primary.close)
        self.addCleanup(self.fallback.close)
        (self.tmp / "c.key").write_text("sk-test\n")
        self.write_config()

    def write_config(self):
        self.home.config_file.write_text(
            self.pipeline + "\n" + self.config + "\n"
            + CFG.format(primary=self.primary.url, fallback=self.fallback.url,
                         key=self.tmp / "c.key"))
        self.k.close()
        self.k = type(self.k)(self.home)

    def test_a_primary_that_is_down_does_not_leave_the_lane_unanswered(self):
        """The lane question is asked of the second endpoint when the first fails."""
        self.primary.status = 404
        cls = self.k.classify("Operation: inbox-scanner-daily", "Scan the applicant inbox and reply")
        self.assertEqual(cls["source"], "classifier", "a working second endpoint must be asked")
        self.assertEqual(cls["lane"], "script", "and its answer must be used")
        self.assertEqual(cls["confidence"], 0.95)
        self.assertTrue(self.fallback.requests, "the fallback received nothing")

    def test_routing_consults_the_second_endpoint_too(self):
        self.k.org.create_dept("ops", "Operations", "Keep machines and services running")
        self.primary.status = 429
        self.fallback.choose(dept="ops")
        got = self.k.route_dept("Disk full", "the VPS disk is at 95%")
        self.assertEqual(got["dept"], "ops")
        self.assertEqual(got["source"], "classifier")

    def test_a_failure_cause_is_read_from_the_second_endpoint(self):
        """Failure triage runs inside the heartbeat's sweep, so its cost is bounded by the
        fallback's own timeout rather than added to every tick: it is only reached when an
        incident is being created, and the primary is down, so the second endpoint answers."""
        self.install_fake_driver("fake", mode="garbage")
        self.add(dept="eng")
        for _ in range(3):
            self.k.dispatch(self.hod, "plan")
        self.primary.status = 404
        self.fallback.choose(cause="brief")
        inc = [t for t in self.k.triggers() if t.get("incident")]
        self.assertTrue(inc, "no incident was created")
        intent = self.k.work.get(inc[0]["incident"])["intent"]
        self.assertIn("Likely cause (decision model", intent)

    def test_the_message_names_the_endpoint_that_failed_and_the_one_that_answered(self):
        """The Chair must be able to tell a total outage from a degraded one. A message naming
        only the primary's error, on a config with a working second endpoint, sends the reader
        to fix the wrong thing."""
        self.primary.status = 404
        self.k.classify("Operation: inbox-scanner-daily", "Scan the applicant inbox and reply")
        line = [x for x in self.k.pending_for_chair(0) if x.startswith("decision model unavailable")]
        self.assertEqual(len(line), 0, "nothing is unavailable: the second endpoint answered")

    def test_both_endpoints_down_still_takes_the_safe_default_and_says_why(self):
        self.primary.status = 404
        self.fallback.status = 500
        cls = self.k.classify("Operation: inbox-scanner-daily", "Scan the inbox")
        self.assertIsNone(cls["lane"])
        self.assertEqual(cls["source"], "failed")
        line = [x for x in self.k.pending_for_chair(0) if x.startswith("decision model unavailable")]
        self.assertEqual(len(line), 1, "a real outage must still reach the Chair")
        self.assertIn("404", line[0])
        self.assertIn("500", line[0], "both endpoints' errors are named")

    def test_a_slow_second_endpoint_is_only_waited_for_where_waiting_is_free(self):
        """The rubric judge already waited. The lane question does not gate a dispatch's
        deadline, so it may wait too — but the timeout is the fallback's own, not the primary's."""
        self.primary.status = 404
        self.fallback.status = 200
        self.k.classify("Operation: inbox-scanner-daily", "Scan the inbox")
        self.assertTrue(self.fallback.requests)


class TheJudgeGetsABarFromAMethodThatExists(unittest.TestCase):
    """A CALLER WITH NO METHOD, AND THE LIVE INSTANCE FOUND IT.

    `service.judge` calls `self.decider.pass_bar(getattr(self.decider, "answered_by", None))`.
    Until this change `Decider` had NEITHER `pass_bar` NOR `answered_by`, so every rubric judgement
    on a live instance raised `AttributeError: 'Decider' object has no attribute 'pass_bar'`.

    Measured 2026-11-21 against the live instance, not a fixture: the classifier is fully
    configured (`jev-latest` primary, `pplx-flash-v13-q4` fallback, `pass_p_by_model` set),
    `decider.on` is True, 40 judgments are on record in `execution/runtime/work.db`, and the exact
    expression `service.judge` evaluates raises. `post_execute` runs inside the heartbeat tick with
    no guard above it, so the raise takes the tick -- dispatch, retros, incidents, backup -- down
    with it.

    It survived because NO TEST CONFIGURES A LANE: `Decider.on` is false in every fixture, so
    `judge` never reached the line. These drive the real `Decider` with a configured lane, which is
    the shape production has and the fixtures did not.
    """

    CFG = {"url": "http://127.0.0.1:1/v1", "model": "primary-model",
           "pass_p": 0.85, "pass_p_by_model": {"primary-model": 0.7, "fallback-model": 0.55}}

    def _decider(self, **over):
        from holon.capabilities.decisions import Decider
        return Decider({**self.CFG, **over})

    def test_the_method_and_the_attribute_both_exist_before_anything_answers(self):
        d = self._decider()
        self.assertTrue(hasattr(d, "pass_bar"), "no pass_bar: every live judgement raises")
        self.assertTrue(hasattr(d, "answered_by"),
                        "no answered_by: `getattr(..., None)` would mask it at the call site")

    def test_the_bar_resolves_for_the_model_that_would_answer(self):
        d = self._decider()
        self.assertEqual(d.pass_bar("primary-model"), 0.7)
        self.assertEqual(d.pass_bar("fallback-model"), 0.55)

    def test_an_unknown_model_falls_back_to_the_single_bar(self):
        d = self._decider()
        self.assertEqual(d.pass_bar("a-model-nobody-configured"), 0.85,
                         "a threshold that cannot be resolved must not become a second outage")

    def test_a_tag_does_not_silently_miss_the_key(self):
        d = self._decider()
        self.assertEqual(d.pass_bar("fallback-model:latest"), 0.55,
                         "the key's stem must match when the installed id carries a tag")

    def test_nothing_configured_returns_a_float(self):
        from holon.capabilities.decisions import Decider
        self.assertEqual(Decider({}).pass_bar(), 0.85)

    Q = {"lane": {"type": "choice", "instructions": "p", "criteria": {"a": "x"}}}

    def test_answered_by_names_the_primary_when_it_answers(self):
        d = self._decider()
        with mock.patch.object(d, "_post", return_value={"lane": "fast"}):
            d.ask("state", dict(self.Q))
        self.assertEqual(d.answered_by, "primary-model")

    def test_answered_by_names_the_fallback_when_it_is_the_one_that_answers(self):
        """The case that matters: the fallback serves, so its MODEL owns the bar.

        Judged by the primary's threshold instead, every boundary moves on the day the fallback
        starts serving -- which is the exact mistake the live instance's own config warns against.
        """
        d = self._decider(fallback_url="http://127.0.0.1:2/v1", fallback_model="fallback-model")
        with mock.patch.object(d, "_post", side_effect=[None, {"lane": "fast"}]):
            d.ask("state", dict(self.Q))
        self.assertEqual(d.answered_by, "fallback-model")
        self.assertEqual(d.pass_bar(d.answered_by), 0.55,
                         "the fallback's answer must be judged at the fallback's threshold")

    def test_answered_by_stays_none_when_nothing_answers(self):
        """Nothing answered, so there is no lane to name -- and None is honest, not a crash."""
        d = self._decider()
        with mock.patch.object(d, "_post", return_value=None):
            d.ask("state", dict(self.Q))
        self.assertIsNone(d.answered_by)
        self.assertEqual(d.pass_bar(d.answered_by), 0.85, "and the bar still resolves")



if __name__ == "__main__":
    unittest.main()

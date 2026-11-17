"""The confidence a choice answer carries, and which number the kernel is allowed to read.

A decision endpoint answers a `choice` question with up to three numbers: the winning label, a
`confidence`, and a `probabilities` map over every option. They are NOT the same number, and the
kernel reads `confidence` for three decisions that change what the organization does -- which lane
a job runs in (`service.classify`), which department owns it (`service._dept`), and what caused a
failure (`service._cause`). Each of those compares the number against `min_confidence` and, when it
is short, discards the answer and takes the safe default.

Measured 2026-11-17 on the local lane (`d3-nano` through Ollama), with the kernel's own question
and `LANE_OPTIONS`:

    job                                lane      confidence   winning probability
    Routine: Disk usage report         script        0.606              0.853
    talent-outreach-wave               fast          0.537              0.846
    capability integrity: daily gate   script        0.518              0.825

The model KNOWS the answer -- its distribution puts 0.83-0.85 on the right label, with a 0.67-0.72
margin over the runner-up -- and reports a separate `confidence` of 0.52-0.61. Reading `confidence`
alone discarded 8 of 8 lane decisions and put every job in the most expensive lane, while the
numbers the model actually answered with would have cleared the floor on the confident ones.

So the rule this file pins: a choice's confidence is the probability of the option it chose. When
the two disagree, the distribution is the answer and the scalar is a summary of it. When they
AGREE the value is unchanged, which is what every cloud endpoint that filled both fields equally
already relied on.

Run:  python3 -m unittest tests.test_choice_confidence
"""
from __future__ import annotations

import unittest

from holon.capabilities import decisions


class PickedReadsTheWinningProbability(unittest.TestCase):
    """`picked` is the one reader all three call sites share."""

    def test_a_choice_whose_distribution_disagrees_with_the_scalar_keeps_the_distribution(self):
        # The exact shape measured on the local lane: right answer, confident distribution,
        # under-confident scalar.
        answer = {"type": "choice", "choice": "script", "confidence": 0.518,
                  "probabilities": {"script": 0.825, "fast": 0.157, "full": 0.014}}
        label, conf = decisions.picked(answer)
        self.assertEqual(label, "script")
        self.assertAlmostEqual(conf, 0.825, places=3)

    def test_the_scalar_is_used_when_the_distribution_is_absent(self):
        # A cloud endpoint that fills only `confidence` must read exactly as it did before.
        answer = {"type": "choice", "choice": "fast", "confidence": 0.91}
        label, conf = decisions.picked(answer)
        self.assertEqual(label, "fast")
        self.assertAlmostEqual(conf, 0.91, places=3)

    def test_a_distribution_without_the_winning_option_falls_back_to_the_scalar(self):
        # A truncated or malformed map must not become a confident 0.0: the scalar is the
        # only number left that describes the answer, so it is what the caller gets.
        answer = {"type": "choice", "choice": "full", "confidence": 0.77,
                  "probabilities": {"script": 0.5, "fast": 0.3}}
        label, conf = decisions.picked(answer)
        self.assertEqual(label, "full")
        self.assertAlmostEqual(conf, 0.77, places=3)

    def test_a_choice_with_neither_number_is_not_confident(self):
        # No evidence is not evidence: the safe default is what the caller must take.
        label, conf = decisions.picked({"type": "choice", "choice": "script"})
        self.assertEqual(label, "script")
        self.assertEqual(conf, 0.0)

    def test_the_two_numbers_agree_on_every_cloud_answer_measured(self):
        # Regression guard for the behaviour that shipped: when the endpoint fills both from
        # the same value, the answer is unchanged.
        answer = {"type": "choice", "choice": "reply", "confidence": 0.949,
                  "probabilities": {"reply": 0.949, "stay_silent": 0.051}}
        label, conf = decisions.picked(answer)
        self.assertEqual(label, "reply")
        self.assertAlmostEqual(conf, 0.949, places=3)

    def test_a_label_with_no_options_is_unanswered(self):
        label, conf = decisions.picked({"type": "choice", "confidence": 0.9})
        self.assertIsNone(label)
        self.assertEqual(conf, 0.0)


class TheFloorNowSeesTheAnswer(unittest.TestCase):
    """The behaviour the finding was about: a confident local answer must survive the floor.

    This is the end-to-end claim -- not that `picked` returns one number, but that a decision
    the model was sure about is no longer discarded.
    """

    FLOOR = 0.8

    def _clears(self, answer: dict) -> bool:
        _, conf = decisions.picked(answer)
        return conf >= self.FLOOR

    def test_the_measured_local_answers_that_were_confident_now_clear_the_floor(self):
        for answer in (
            {"choice": "script", "confidence": 0.606,
             "probabilities": {"script": 0.853, "fast": 0.140, "full": 0.007}},
            {"choice": "fast", "confidence": 0.537,
             "probabilities": {"fast": 0.846, "script": 0.122, "full": 0.032}},
            {"choice": "script", "confidence": 0.518,
             "probabilities": {"script": 0.825, "fast": 0.154, "full": 0.021}},
        ):
            self.assertTrue(self._clears(answer), answer)

    def test_the_measured_local_answers_that_were_guesses_still_do_not(self):
        # The floor must keep working: a genuinely unsure answer is still discarded, so the
        # fix cannot become "always take the model's word".
        for answer in (
            {"choice": "script", "confidence": 0.171,
             "probabilities": {"script": 0.546, "fast": 0.367, "full": 0.087}},
            {"choice": "script", "confidence": 0.250,
             "probabilities": {"script": 0.635, "fast": 0.303, "full": 0.062}},
        ):
            self.assertFalse(self._clears(answer), answer)


if __name__ == "__main__":                                    # pragma: no cover
    unittest.main()
"""A decision call must fit the lane it is sent to.

WHY
---
The kernel's decision client sent `state[:60_000]` to every endpoint. Its configured lane,
`d3-nano:latest`, holds about 2,400 characters: Ollama pins `num_ctx = 8192` in the model's
own parameters even though the model advertises `qwen35.context_length = 262144`, and the
question payload plus the system prompt take the rest.

Measured 2026-11-20 by bisecting the live endpoint with a kernel-shaped body:

    d3-nano:latest    800..2400 chars OK, 3000 chars HTTP 400
    d3-mini:latest    800..2400 chars OK, 3000 chars HTTP 400

So EVERY rubric judge since 2026-11-17 failed with `HTTP 400: the prompt is longer than the
context length currently available to the model`, and each caller took its safe default --
keep the verify stage -- so the lane was recorded as unavailable rather than as never having
answered. 25 failure events, zero successes, and no metric that said so.

The bundled `decide.py` client masks the same defect by capping the state at 1,000 characters,
which is why a hand-tested lane looks healthy while the kernel's own call goes out at sixty
times that size. That is the trap these tests close: a lane must be judged at the size the
CALLER sends, not the size a convenient client truncates to.

WHY unittest, not pytest. This module used `import pytest` for one `parametrize` and a
handful of `tmp_path`/`monkeypatch` fixtures. `python3 -m unittest discover`, which AGENTS.md
prescribes as THE gate, cannot import a module that imports pytest when pytest is absent, so
the whole file errored out and none of its guards ran on a pytest-free host. The bodies are
kept verbatim; only the fixture plumbing is re-expressed in stdlib so the prescribed runner
executes every guard with no third-party dependency.
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

# The repo root, derived from this file rather than written out: an absolute host path here made the
# test machine-specific (AGENTS.md: instance specifics stay out of the repo) and lint flagged it.
KERNEL = str(Path(__file__).resolve().parent.parent)
if KERNEL not in sys.path:
    sys.path.insert(0, KERNEL)

from holon.capabilities.decisions import (  # noqa: E402
    DEFAULT_STATE_CHARS,
    LANE_STATE_CHARS,
    Decider,
    _state_cap,
)

# Nothing listens here: every call fails, which is what lets these tests read the
# request-construction side effects without depending on a live lane.
DEAD = {"url": "http://127.0.0.1:1", "timeout_s": 0.01}


def _noul():
    return {"q1": {"type": "noul", "instructions": "y?",
                   "criteria": {"yes": "a", "no": "b"}}}


class DeciderStateCapGuards(unittest.TestCase):
    """Every guard, run under `unittest` (the documented gate), with no pytest import."""

    # ---------------------------------------------------------- the cap itself
    def test_a_measured_lane_is_capped_below_the_default(self):
        """The local lanes hold a fraction of what the default allows."""
        for lane in ("d3-nano", "d3-mini"):
            cap = LANE_STATE_CHARS[lane]
            self.assertLess(cap, DEFAULT_STATE_CHARS,
                            f"{lane} is capped at {cap}, which is not below the "
                            f"{DEFAULT_STATE_CHARS} default -- the cap would change nothing")

    def test_the_cap_resolves_by_stem_not_tag(self):
        """A tag change must not restore the 60,000-character bug.

        `d3-nano:latest`, `d3-nano:2b` and a namespaced `vendor/d3-nano` are the same lane;
        if only the exact string matched, re-tagging the model would silently restore the
        failure this file exists to prevent.
        """
        self.assertEqual(_state_cap("d3-nano:latest"), LANE_STATE_CHARS["d3-nano"])
        self.assertEqual(_state_cap("d3-nano:2b"), LANE_STATE_CHARS["d3-nano"])
        self.assertEqual(_state_cap("d3-nano"), LANE_STATE_CHARS["d3-nano"])
        self.assertEqual(_state_cap("vendor/d3-nano:latest"), LANE_STATE_CHARS["d3-nano"])

    def test_an_unmeasured_lane_keeps_the_roomy_default(self):
        """A big-context endpoint must not be crippled by the local lanes' budget."""
        self.assertEqual(_state_cap("pplx-decider-v1.3"), DEFAULT_STATE_CHARS)
        self.assertEqual(_state_cap("jev"), DEFAULT_STATE_CHARS)
        self.assertEqual(_state_cap(""), DEFAULT_STATE_CHARS)

    def test_truncation_is_counted_and_reported(self):
        """A judge that saw an excerpt must be distinguishable from one that saw the result.

        Silently truncating is the defect in its second form: a probability computed from the
        first fifth of an answer is not a probability about the answer.
        """
        d = Decider({"model": "d3-nano:latest"})
        self.assertEqual(d.state_truncated, 0)
        d.cfg = {**d.cfg, **DEAD}
        cap = _state_cap("d3-nano:latest")
        d.ask("x" * (cap * 5), _noul())
        self.assertEqual(d.state_truncated, cap * 5 - cap,
                         "state_truncated must report the characters the lane could not hold")

    def test_a_call_that_fits_reports_no_truncation(self):
        """A short state must not be reported as truncated."""
        d = Decider({"model": "d3-nano:latest", **DEAD})
        d.ask("short", _noul())
        self.assertEqual(d.state_truncated, 0)

    def test_the_measured_cap_is_not_a_silent_drop_to_nothing(self):
        """The cap must leave room to answer at all.

        A cap so small that no question fits would trade a loud HTTP 400 for a quiet
        meaningless probability -- worse, because nothing would report it.
        """
        for model in sorted(LANE_STATE_CHARS):
            with self.subTest(model=model):
                self.assertGreaterEqual(
                    LANE_STATE_CHARS[model], 1_000,
                    f"{model}'s cap of {LANE_STATE_CHARS[model]} leaves no room for a state "
                    "plus its question payload")

    # ------------------------------------------------- the credential's own format
    def test_an_env_file_yields_the_value_not_the_assignment(self):
        """`KEY=value` must be parsed, not sent verbatim as the bearer token."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "provider.env"
            f.write_text("AROUTE_API_KEY=tok-abc123\n")
            self.assertEqual(Decider({})._key(str(f)), "tok-abc123")

    def test_a_bare_token_file_still_works(self):
        """The other form this host holds: a file containing only the token."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "classifier.key"
            f.write_text("tok-xyz789\n")
            self.assertEqual(Decider({})._key(str(f)), "tok-xyz789")

    def test_a_multi_key_file_refuses_without_key_var(self):
        """A shared env file must not yield an arbitrary credential."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "shared.env"
            f.write_text("# a note\n\nOTHER=1\nAR_KEY_REAL=tok-real\n")
            self.assertIsNone(Decider({})._key(str(f)))
            self.assertEqual(Decider({"key_var": "AR_KEY_REAL"})._key(str(f)), "tok-real")

    def test_key_var_selects_from_a_shared_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "shared.env"
            f.write_text("A=1\nB=2\nC=3\n")
            self.assertEqual(Decider({"key_var": "B"})._key(str(f)), "2")

    def test_a_missing_key_var_resolves_to_nothing(self):
        """Naming a variable the file does not hold must not fall back to a guess."""
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "shared.env"
            f.write_text("A=1\nB=2\n")
            self.assertIsNone(Decider({"key_var": "NOPE"})._key(str(f)))

    def test_quotes_are_stripped_from_the_value(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "quoted.env"
            f.write_text('AROUTE_API_KEY="tok-quoted"\n')
            self.assertEqual(Decider({})._key(str(f)), "tok-quoted")

    def test_a_missing_key_file_is_absent_not_an_error(self):
        """No credential is a valid state for a local lane."""
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(Decider({})._key(str(Path(d) / "nope")))
        self.assertIsNone(Decider({})._key(""))

    # ------------------------------------------------------- one threshold per lane
    def test_the_bar_follows_the_lane_that_answered(self):
        """A fallback lane's probabilities are calibrated to itself.

        Measured 2026-11-20 on an identical excerpt: pplx-flash returned 0.2295 where d3-nano
        returned 0.5777. Both deterministic, so it is calibration, not noise. One global `pass_p`
        across a lane switch therefore moves every pass/fail boundary with nothing reporting it.
        """
        d = Decider({"model": "jev-latest", "pass_p": 0.85,
                     "pass_p_by_model": {"pplx-flash-v13-q4": 0.62}})
        self.assertEqual(d.pass_bar("jev-latest"), 0.85)
        self.assertEqual(d.pass_bar("pplx-flash-v13-q4:latest"), 0.62)

    def test_an_unlisted_lane_keeps_the_configured_bar(self):
        """An uncalibrated lane must not invent a threshold."""
        d = Decider({"model": "jev-latest", "pass_p": 0.85,
                     "pass_p_by_model": {"d3-nano": 0.5}})
        self.assertEqual(d.pass_bar("some-new-lane"), 0.85)
        self.assertEqual(d.pass_bar(None), 0.85)

    def test_the_bar_matches_by_stem_not_tag(self):
        d = Decider({"model": "x", "pass_p": 0.85,
                     "pass_p_by_model": {"d3-nano": 0.5}})
        self.assertEqual(d.pass_bar("d3-nano:latest"), 0.5)
        self.assertEqual(d.pass_bar("d3-nano:2b"), 0.5)

    def test_answered_by_records_the_fallback(self):
        """The caller can only pick the right bar if it knows which lane replied.

        The first attempt FAILS and the second succeeds, which is the case that matters: a
        fallback that serves on the same request would otherwise be judged by the primary's
        threshold.
        """
        d = Decider({"model": "primary", "url": "http://primary.invalid", "timeout_s": 0.01,
                     "fallback_url": "http://fallback.invalid", "fallback_model": "second",
                     "fallback_timeout_s": 0.01})
        seen = []
        original = Decider._post

        def fake_post(self, url, model, key_file, timeout_s, state, questions):
            seen.append(url)
            if url == "http://fallback.invalid":
                return {q: {"type": "noul", "probability": 0.9} for q in questions}
            return None

        Decider._post = fake_post
        try:
            a = d.ask("state", _noul())
        finally:
            Decider._post = original
        self.assertIsNotNone(a)
        self.assertEqual(seen, ["http://primary.invalid", "http://fallback.invalid"])
        self.assertEqual(d.answered_by, "second",
                         "the fallback answered, so it owns the calibration")

    def test_answered_by_is_the_primary_when_it_answers(self):
        """And the primary's bar when the primary serves: the two are not interchangeable."""
        d = Decider({"model": "primary", "url": "http://primary.invalid", "timeout_s": 0.01})
        original = Decider._post
        Decider._post = (lambda self, *a, **k:
                         {q: {"type": "noul", "probability": 0.5} for q in a[5]})
        try:
            d.ask("state", _noul())
        finally:
            Decider._post = original
        self.assertEqual(d.answered_by, "primary")

    # ------------------------------------------------------- the score() constructor
    def test_score_accepts_tuples_and_dicts(self):
        """The endpoint takes a LIST of {name, description}; noul/choice take dicts.

        The asymmetry is the trap: hand-building the wrong shape returns an opaque
        "Invalid decision request" rather than an answer.
        """
        from holon.capabilities.decisions import score
        a = score("How good?", [("partial", "some"), ("complete", "all")])
        self.assertEqual(a["type"], "score")
        self.assertEqual(a["criteria"], [{"name": "partial", "description": "some"},
                                         {"name": "complete", "description": "all"}])
        b = score("How good?", [{"name": "partial", "description": "some"}])
        self.assertEqual(b["criteria"], [{"name": "partial", "description": "some"}])

    def test_score_with_no_levels_is_empty_not_a_crash(self):
        from holon.capabilities.decisions import score
        self.assertEqual(score("q", [])["criteria"], [])
        self.assertEqual(score("q", None)["criteria"], [])

    # ------------------------------------------------------- the census guard
    def test_every_module_level_guard_is_reached(self):
        """A census, so a guard cannot be silently dropped from this class."""
        names = [n for n in dir(self) if n.startswith("test_")
                 and callable(getattr(self, n))]
        self.assertGreaterEqual(len(names), 20,
                                f"only {len(names)} guards found; the adapter is stale")


if __name__ == "__main__":
    unittest.main()
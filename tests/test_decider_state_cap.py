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
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pytest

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


def test_a_measured_lane_is_capped_below_the_default():
    """The local lanes hold a fraction of what the default allows."""
    for lane in ("d3-nano", "d3-mini"):
        cap = LANE_STATE_CHARS[lane]
        assert cap < DEFAULT_STATE_CHARS, (
            f"{lane} is capped at {cap}, which is not below the {DEFAULT_STATE_CHARS} "
            "default -- the cap would change nothing")


def test_the_cap_resolves_by_stem_not_tag():
    """A tag change must not restore the 60,000-character bug.

    `d3-nano:latest`, `d3-nano:2b` and a namespaced `vendor/d3-nano` are the same lane;
    if only the exact string matched, re-tagging the model would silently restore the
    failure this file exists to prevent.
    """
    assert _state_cap("d3-nano:latest") == LANE_STATE_CHARS["d3-nano"]
    assert _state_cap("d3-nano:2b") == LANE_STATE_CHARS["d3-nano"]
    assert _state_cap("d3-nano") == LANE_STATE_CHARS["d3-nano"]
    assert _state_cap("vendor/d3-nano:latest") == LANE_STATE_CHARS["d3-nano"]


def test_an_unmeasured_lane_keeps_the_roomy_default():
    """A big-context endpoint must not be crippled by the local lanes' budget."""
    assert _state_cap("pplx-decider-v1.3") == DEFAULT_STATE_CHARS
    assert _state_cap("jev") == DEFAULT_STATE_CHARS
    assert _state_cap("") == DEFAULT_STATE_CHARS


def test_truncation_is_counted_and_reported():
    """A judge that saw an excerpt must be distinguishable from one that saw the result.

    Silently truncating is the defect in its second form: a probability computed from the
    first fifth of an answer is not a probability about the answer.
    """
    d = Decider({"model": "d3-nano:latest"})
    assert d.state_truncated == 0

    d.cfg = {**d.cfg, **DEAD}
    cap = _state_cap("d3-nano:latest")
    d.ask("x" * (cap * 5), _noul())
    assert d.state_truncated == cap * 5 - cap, (
        "state_truncated must report the characters the lane could not hold")


def test_a_call_that_fits_reports_no_truncation():
    """A short state must not be reported as truncated."""
    d = Decider({"model": "d3-nano:latest", **DEAD})
    d.ask("short", _noul())
    assert d.state_truncated == 0


@pytest.mark.parametrize("model", sorted(LANE_STATE_CHARS))
def test_the_measured_cap_is_not_a_silent_drop_to_nothing(model):
    """The cap must leave room to answer at all.

    A cap so small that no question fits would trade a loud HTTP 400 for a quiet
    meaningless probability -- worse, because nothing would report it.
    """
    assert LANE_STATE_CHARS[model] >= 1_000, (
        f"{model}'s cap of {LANE_STATE_CHARS[model]} leaves no room for a state plus its "
        "question payload")

# ------------------------------------------------------- the credential's own format
def test_an_env_file_yields_the_value_not_the_assignment(tmp_path):
    """`KEY=value` must be parsed, not sent verbatim as the bearer token.

    The aroute gateway's canonical store is `~/.config/jcode/provider-aroute.env`, mode 0600,
    holding `AROUTE_API_KEY=<token>`. Reading it whole would send
    `AROUTE_API_KEY=eyJ...` as the credential, which the gateway rejects as an unknown key --
    and that failure reads exactly like an unreachable endpoint, which is how a healthy lane
    gets diagnosed as dead.
    """
    f = tmp_path / "provider.env"
    f.write_text("AROUTE_API_KEY=tok-abc123\n")
    assert Decider({})._key(str(f)) == "tok-abc123"


def test_a_bare_token_file_still_works(tmp_path):
    """The other form this host holds: a file containing only the token."""
    f = tmp_path / "classifier.key"
    f.write_text("tok-xyz789\n")
    assert Decider({})._key(str(f)) == "tok-xyz789"


def test_a_multi_key_file_refuses_without_key_var(tmp_path):
    """A shared env file must not yield an arbitrary credential.

    `~/.config/ar/ar.env` holds dozens of `AR_KEY_*` pairs. Returning the first one sends an
    unrelated provider's key and the endpoint answers `HTTP 401`, which reads like a rejected
    credential rather than a mis-selected one. Refusing is the honest answer; `key_var` is how
    the caller says which one it means.
    """
    f = tmp_path / "shared.env"
    f.write_text("# a note\n\nOTHER=1\nAR_KEY_REAL=tok-real\n")
    assert Decider({})._key(str(f)) is None
    assert Decider({"key_var": "AR_KEY_REAL"})._key(str(f)) == "tok-real"


def test_key_var_selects_from_a_shared_file(tmp_path):
    f = tmp_path / "shared.env"
    f.write_text("A=1\nB=2\nC=3\n")
    assert Decider({"key_var": "B"})._key(str(f)) == "2"


def test_a_missing_key_var_resolves_to_nothing(tmp_path):
    """Naming a variable the file does not hold must not fall back to a guess."""
    f = tmp_path / "shared.env"
    f.write_text("A=1\nB=2\n")
    assert Decider({"key_var": "NOPE"})._key(str(f)) is None


def test_quotes_are_stripped_from_the_value(tmp_path):
    f = tmp_path / "quoted.env"
    f.write_text('AROUTE_API_KEY="tok-quoted"\n')
    assert Decider({})._key(str(f)) == "tok-quoted"


def test_a_missing_key_file_is_absent_not_an_error(tmp_path):
    """No credential is a valid state for a local lane."""
    assert Decider({})._key(str(tmp_path / "nope")) is None
    assert Decider({})._key("") is None


# ------------------------------------------------------- one threshold per lane
def test_the_bar_follows_the_lane_that_answered():
    """A fallback lane's probabilities are calibrated to itself.

    Measured 2026-11-20 on an identical excerpt: pplx-flash returned 0.2295 where d3-nano
    returned 0.5777. Both deterministic, so it is calibration, not noise. One global `pass_p`
    across a lane switch therefore moves every pass/fail boundary with nothing reporting it.
    """
    d = Decider({"model": "jev-latest", "pass_p": 0.85,
                 "pass_p_by_model": {"pplx-flash-v13-q4": 0.62}})
    assert d.pass_bar("jev-latest") == 0.85
    assert d.pass_bar("pplx-flash-v13-q4:latest") == 0.62


def test_an_unlisted_lane_keeps_the_configured_bar():
    """An uncalibrated lane must not invent a threshold."""
    d = Decider({"model": "jev-latest", "pass_p": 0.85,
                 "pass_p_by_model": {"d3-nano": 0.5}})
    assert d.pass_bar("some-new-lane") == 0.85
    assert d.pass_bar(None) == 0.85


def test_the_bar_matches_by_stem_not_tag():
    d = Decider({"model": "x", "pass_p": 0.85,
                 "pass_p_by_model": {"d3-nano": 0.5}})
    assert d.pass_bar("d3-nano:latest") == 0.5
    assert d.pass_bar("d3-nano:2b") == 0.5


def test_answered_by_records_the_fallback(monkeypatch):
    """The caller can only pick the right bar if it knows which lane replied.

    The first attempt FAILS and the second succeeds, which is the case that matters: a fallback
    that serves on the same request would otherwise be judged by the primary's threshold -- the
    one mistake the live instance's own config warns against ("never compare a pplx number against
    a d3 threshold"). Driving it with two dead endpoints proves nothing, because nothing answered.
    """
    d = Decider({"model": "primary", "url": "http://primary.invalid", "timeout_s": 0.01,
                 "fallback_url": "http://fallback.invalid", "fallback_model": "second",
                 "fallback_timeout_s": 0.01})
    seen = []

    def fake_post(self, url, model, key_file, timeout_s, state, questions):
        seen.append(url)
        if url == "http://fallback.invalid":
            return {q: {"type": "noul", "probability": 0.9} for q in questions}
        return None

    monkeypatch.setattr(Decider, "_post", fake_post)
    a = d.ask("state", _noul())
    assert a is not None and seen == ["http://primary.invalid", "http://fallback.invalid"]
    assert d.answered_by == "second", "the fallback answered, so it owns the calibration"


def test_answered_by_is_the_primary_when_it_answers(monkeypatch):
    """And the primary's bar when the primary serves: the two are not interchangeable."""
    d = Decider({"model": "primary", "url": "http://primary.invalid", "timeout_s": 0.01})
    monkeypatch.setattr(Decider, "_post",
                        lambda self, *a, **k: {q: {"type": "noul", "probability": 0.5}
                                               for q in a[5]})
    d.ask("state", _noul())
    assert d.answered_by == "primary"


# ------------------------------------------------------- the score() constructor
def test_score_accepts_tuples_and_dicts():
    """The endpoint takes a LIST of {name, description}; noul/choice take dicts.

    The asymmetry is the trap: hand-building the wrong shape returns an opaque
    "Invalid decision request" rather than an answer.
    """
    from holon.capabilities.decisions import score
    a = score("How good?", [("partial", "some"), ("complete", "all")])
    assert a["type"] == "score"
    assert a["criteria"] == [{"name": "partial", "description": "some"},
                             {"name": "complete", "description": "all"}]
    b = score("How good?", [{"name": "partial", "description": "some"}])
    assert b["criteria"] == [{"name": "partial", "description": "some"}]


def test_score_with_no_levels_is_empty_not_a_crash():
    from holon.capabilities.decisions import score
    assert score("q", [])["criteria"] == []
    assert score("q", None)["criteria"] == []


# ------------------------------------------------------- the unittest adapter
# WHY THIS EXISTS. The twenty tests above are plain functions with bare `assert`, one
# `pytest.mark.parametrize`, and one `tmp_path` fixture -- pytest idioms. `python3 -m unittest
# discover`, which AGENTS.md prescribes as THE gate, collects only `TestCase` methods, so not one
# of them ran: the suite reported green over twenty guards that had never fired. The kernel's own
# `tests.unreachable` lint rule found it in round 52.
#
# The bodies are correct and are kept. This adapter calls each one so the prescribed runner
# actually executes them; pytest still collects the originals. A guard nothing runs is the same
# defect class as a test that asserts nothing.
class DeciderStateCapGuards(unittest.TestCase):
    """Runs the module-level guards under `unittest`, which is the documented gate."""

    def test_every_module_level_guard_is_reached(self):
        """A census, so the adapter cannot silently fall behind the list above."""
        import sys as _sys
        mod = _sys.modules[__name__]
        names = [n for n in dir(mod) if n.startswith("test_") and callable(getattr(mod, n))]
        self.assertGreaterEqual(len(names), 20,
                                f"only {len(names)} module-level guards found; the adapter is stale")

    def test_the_measured_lane_is_capped_below_the_default(self):
        test_a_measured_lane_is_capped_below_the_default()

    def test_the_cap_resolves_by_stem_not_tag(self):
        test_the_cap_resolves_by_stem_not_tag()

    def test_an_unmeasured_lane_keeps_the_roomy_default(self):
        test_an_unmeasured_lane_keeps_the_roomy_default()

    def test_a_call_that_fits_reports_no_truncation(self):
        test_a_call_that_fits_reports_no_truncation()

    def test_the_measured_cap_is_not_a_silent_drop_to_nothing(self):
        for model in sorted(LANE_STATE_CHARS):
            with self.subTest(model=model):
                test_the_measured_cap_is_not_a_silent_drop_to_nothing(model)

    def test_an_env_file_yields_the_value_not_the_assignment(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as d:
            class _P:
                def __init__(self, base): self.base = Path(base)
                def __truediv__(self, other): return self.base / other
            test_an_env_file_yields_the_value_not_the_assignment(_P(d))

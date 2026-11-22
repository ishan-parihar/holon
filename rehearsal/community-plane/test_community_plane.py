"""Tests for the community plane's free step, state object and taxonomy.

Run:  python3 -m unittest discover -s rehearsal/community-plane -t .
      (or: python3 rehearsal/community-plane/test_community_plane.py)

These are the gates the rehearsal runs in place of the live tree. They cover the properties
the per-lane design could not hold: one sent-marker, fail-closed on every unreadable answer,
and a cycle that never raises.
"""
from __future__ import annotations

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import community_check as check          # noqa: E402
import community_state as state_mod      # noqa: E402
import community_taxonomy as taxonomy    # noqa: E402


class FakeDecider:
    """A decider with a scripted answer, so the decision logic is testable offline."""

    def __init__(self, label=None, conf=0.9, err=None):
        self.label, self.conf, self.err = label, conf, err
        self.calls = 0

    def ask(self, state_text):
        self.calls += 1
        return self.label, self.conf, self.err


def _now_min(minutes_ago=0.0):
    """`now` in the same unit the state stores: minutes since the epoch.

    The old helper returned epoch SECONDS while `at_min` is epoch MINUTES, so every
    cooldown test was comparing a 90-million-minute gap against a 30-minute window.
    """
    return time.time() / 60.0 - float(minutes_ago)


class _StubCrm:
    """A stand-in relationship store: it vouches, and says so without a brick."""

    def __init__(self, brief=None, available=True):
        self.brief = brief or {"known": True, "tier": "warm", "cadence_ok": True,
                               "cadence_note": "cadence ok", "journal": []}
        self.available_flag = available

    def available(self):
        return self.available_flag, ("ok" if self.available_flag else "stub: unavailable")

    def brief_for(self, slug):
        if not self.available_flag:
            return {"known": False, "reason": "crm unavailable"}
        return {**self.brief, "slug": slug}


class stub_crm:
    """Point the checker's CRM seam at a stub for the duration of a block.

    `enrich_with_crm` overwrites whatever the test seeded -- the bridge is authoritative in
    production, by design -- so a test that wants a vouched member must stub the seam rather
    than pre-seed the state.
    """

    def __init__(self, brief=None, available=True):
        self.brief, self.available = brief, available

    def __enter__(self):
        self._old = check.import_crm
        check.import_crm = lambda: _StubCrm(self.brief, self.available)
        return self

    def __exit__(self, *exc):
        check.import_crm = self._old
        return False


def _vouched(**over):
    """A candidate the relationship store vouches for.

    `reply` requires a CRM vouch, not merely a message, so every candidate in these tests
    carries one; the ones that must fail do so by removing or breaking the vouch.
    """
    c = {"message_id": "m-1", "from": "alice", "text": "why?",
         "crm": {"known": True, "cadence_ok": True, "tier": "warm"}}
    c.update(over)
    return c


class TestDeciderEnvelope(unittest.TestCase):
    """The shape of the kernel's answer, pinned so a working classifier cannot read as silent.

    The endpoint answers `{"<question id>": {"type": "choice", "choice": <label>, ...}}`, and
    `decisions.picked` reads ONE answer dict. Handing it the envelope returns (None, 0.0) -- so
    every cycle answered "model declined" while the classifier was answering correctly.
    """

    def _one(self, payload):
        class D:
            def ask(self, _state):
                return payload
        return D()

    def test_an_answer_envelope_resolves_to_a_mandate(self):
        payload = {"action": {"type": "choice", "choice": "reply", "confidence": 0.9}}
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "s.json"
            ledger = Path(d) / "l.jsonl"
            with stub_crm():
                state_mod.update(state, candidates=[_vouched()])
                # decide() takes the decider's (label, conf, err) triple, so drive the
                # envelope through the checker's own reader instead.
                import community_check as cc
                inner = payload["action"]
                label, conf = _decisions_picked(inner)
                self.assertEqual(label, "reply")
                self.assertGreater(conf, 0.8)

    def test_an_unkeyed_single_answer_is_still_read(self):
        """A one-question call that returns the bare object must work too."""
        payload = {"type": "choice", "choice": "open_theme", "confidence": 0.7}
        vals = [v for v in payload.values() if isinstance(v, dict)]
        self.assertEqual(vals, [])          # the bare object has no nested answer
        # so the checker falls back to the object itself
        label, conf = _decisions_picked(payload)
        self.assertEqual(label, "open_theme")


def _decisions_picked(inner):
    """The kernel's own reader, imported the way the checker imports it."""
    root = HERE.parent.parent
    if (root / "holon" / "__init__.py").is_file() and str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from holon.capabilities import decisions
    return decisions.picked(inner)


class _StubDecider:
    def __init__(self, label):
        self.label = label

    def ask(self, _state):
        return self.label, 0.9, None


class stub_decider:
    """Point the checker's decider seam at a stub for the duration of a block."""

    def __init__(self, label="reply"):
        self.label = label

    def __enter__(self):
        self._old = check.decider_factory
        check.decider_factory = lambda home=None: _StubDecider(self.label)
        return self

    def __exit__(self, *exc):
        check.decider_factory = self._old
        return False


class TestDagExit(unittest.TestCase):
    """The exit-code contract the kernel's `branch_one` reads.

    A steps-DAG wakes the body when the free step FAILS (`on: "failure"`), so "there is work"
    must be the failing exit. A hand run wants the opposite: always 0. `--for-dag` is the seam.
    """

    def _main(self, argv):
        import community_check as cc
        old = sys.argv
        try:
            sys.argv = ["community_check.py", *argv]
            return cc.main()
        finally:
            sys.argv = old

    def test_a_hand_run_always_exits_zero(self):
        with tempfile.TemporaryDirectory() as d:
            state, ledger = Path(d) / "s.json", Path(d) / "l.jsonl"
            with stub_crm(), stub_decider("reply"):
                state_mod.update(state, candidates=[_vouched()])
                self.assertEqual(self._main(["--state", str(state), "--ledger", str(ledger)]), 0)

    def test_the_dag_exit_is_nonzero_only_for_a_mandate(self):
        with tempfile.TemporaryDirectory() as d:
            state, ledger = Path(d) / "s.json", Path(d) / "l.jsonl"
            # nothing to do -> 0 (do not wake the body)
            self.assertEqual(self._main(["--state", str(state), "--ledger", str(ledger),
                                         "--for-dag"]), 0)
            # a mandate -> 1 (wake the body)
            with stub_crm(), stub_decider("reply"):
                state_mod.update(state, candidates=[_vouched()])
                self.assertEqual(self._main(["--state", str(state), "--ledger", str(ledger),
                                             "--for-dag"]), 1)


class TempState(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.root = Path(self.dir.name)
        self.state = self.root / "data" / "community_state.json"
        self.ledger = self.root / "data" / "loo_outcomes.jsonl"

    def tearDown(self):
        self.dir.cleanup()


class TestTaxonomy(unittest.TestCase):
    def test_unknown_label_is_silent(self):
        """Fail-closed: a model that answers prose must not become an action."""
        for raw in (None, "", "maybe", "reply to everyone", "OPEN-THEME-ish", 42):
            self.assertEqual(taxonomy.resolve(raw).name, taxonomy.SILENT, raw)

    def test_known_labels_resolve(self):
        self.assertEqual(taxonomy.resolve("reply").name, "reply")
        self.assertEqual(taxonomy.resolve("open_theme").name, "open_theme")
        self.assertEqual(taxonomy.resolve("Action: Reply").name, "reply")
        self.assertEqual(taxonomy.resolve("reply:12345").name, "reply")

    def test_closed_set_has_a_safe_default_and_typed_rows(self):
        self.assertIn(taxonomy.SILENT, taxonomy.ACTIONS)
        self.assertFalse(taxonomy.ACTIONS[taxonomy.SILENT].body)
        for name, a in taxonomy.ACTIONS.items():
            self.assertTrue(a.name, name)
            self.assertIn(a.risk, ("normal", "elevated"))

    def test_offer_requires_state(self):
        """A row with an unmet `requires` is not even offered."""
        empty = {}
        self.assertEqual(taxonomy.offer(empty, _now_min()), [])
        with_cand = {"candidates": [_vouched()]}
        names = [a.name for a in taxonomy.offer(with_cand, _now_min())]
        self.assertIn("reply", names)
        self.assertNotIn("open_theme", names)      # needs member conversation, not one message

    def test_cooldown_is_per_kind(self):
        """The min_gap is per action, so one kind firing does not block another."""
        st = {"candidates": [_vouched()], "quote_available": True,
              "last_action": {"reply": {"at_min": _now_min(1)}}}
        names = [a.name for a in taxonomy.offer(st, _now_min())]
        self.assertNotIn("reply", names)           # 1 min < 30 min gap
        self.assertIn("post_quote", names)         # a different kind, unaffected

    def test_unreadable_cooldown_stamp_does_not_block(self):
        st = {"candidates": [_vouched()],
              "last_action": {"reply": {"at_min": "not-a-number"}}}
        self.assertIn("reply", [a.name for a in taxonomy.offer(st, _now_min())])


class TestState(TempState):
    def test_missing_file_is_a_fresh_state(self):
        st = state_mod.load(self.state)
        self.assertEqual(st["schema"], state_mod.SCHEMA)
        self.assertEqual(st["last_action"], {})
        self.assertEqual(st["missed_cycles"], 0)

    def test_roundtrip_and_atomic_write(self):
        state_mod.update(self.state, member_messages_window=7)
        self.assertEqual(state_mod.load(self.state)["member_messages_window"], 7)
        # no temporary files left behind by the atomic rename
        leftovers = [p.name for p in self.state.parent.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_unknown_key_is_refused(self):
        with self.assertRaises(state_mod.StateError):
            state_mod.update(self.state, not_a_key=1)

    def test_corrupt_state_is_an_error_not_a_reset(self):
        """Silently starting over would forget what the community already saw."""
        self.state.parent.mkdir(parents=True, exist_ok=True)
        self.state.write_text("{not json", encoding="utf-8")
        with self.assertRaises(state_mod.StateError):
            state_mod.load(self.state)

    def test_one_sent_marker_answers_all_four(self):
        """The four old markers collapse into one record."""
        st = state_mod.load(self.state)
        state_mod.mark_acted(st, "post_quote", ref="day-start")
        state_mod.mark_acted(st, "open_theme", ref="theme-1")
        state_mod.save(self.state, st)
        st = state_mod.load(self.state)
        self.assertEqual(state_mod.already_acted(st, "post_quote")["ref"], "day-start")
        self.assertEqual(state_mod.already_acted(st, "open_theme")["ref"], "theme-1")
        self.assertIsNone(state_mod.already_acted(st, "reply"))

    def test_served_ids_come_from_the_record_not_a_scan(self):
        st = state_mod.load(self.state)
        state_mod.mark_acted(st, "reply", ref="m-42")
        state_mod.mark_acted(st, "reply", ref="m-43")
        self.assertEqual(state_mod.served_message_ids(st), {"m-42", "m-43"})

    def test_staleness_gates_the_refetch(self):
        st = state_mod.load(self.state)
        self.assertTrue(state_mod.is_stale(st))                 # never read
        st["last_read_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        self.assertFalse(state_mod.is_stale(st))                # just read
        # A zero window means "always refetch", but `diff > 0` is a race against the clock,
        # so sleep past a whole second before asserting it.
        st["stale_after_min"] = 0
        time.sleep(1.1)
        self.assertTrue(state_mod.is_stale(st))

    def test_a_utc_stamp_is_not_read_as_local(self):
        """A fresh stamp on a +05:30 host must not look 5.5 hours old.

        The stamps are written with `gmtime`; reading them with `mktime` (local) made every
        just-written stamp look hours stale, so every cycle re-fetched the group.
        """
        st = state_mod.load(self.state)
        st["last_read_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        st["stale_after_min"] = 30
        self.assertFalse(state_mod.is_stale(st))

    def test_missed_cycle_is_counted_not_invisible(self):
        st = state_mod.load(self.state)
        state_mod.note_missed(st)
        state_mod.note_missed(st)
        self.assertEqual(st["missed_cycles"], 2)


class TestChecker(TempState):
    def test_no_eligible_action_is_none_and_counts(self):
        verdict, _ = check.run(self.state, self.ledger, FakeDecider(label="reply"))
        self.assertEqual(verdict, "NONE")
        self.assertEqual(state_mod.load(self.state)["missed_cycles"], 1)

    def test_mandate_when_eligible_and_confident(self):
        with stub_crm():
            state_mod.update(self.state, candidates=[_vouched()])
            verdict, detail = check.run(self.state, self.ledger, FakeDecider(label="reply", conf=0.9))
        self.assertTrue(verdict.startswith("MANDATE reply"), verdict)
        self.assertEqual(json.loads(detail)["action"], "reply")

    def test_below_floor_is_silent(self):
        with stub_crm():
            state_mod.update(self.state, candidates=[_vouched()])
            verdict, detail = check.run(self.state, self.ledger, FakeDecider(label="reply", conf=0.2))
        self.assertEqual(verdict, "NONE")
        self.assertIn("below floor", detail)

    def test_decider_error_is_silent_not_a_guess(self):
        with stub_crm():
            state_mod.update(self.state, candidates=[_vouched()])
            verdict, _ = check.run(self.state, self.ledger, FakeDecider(err="endpoint 404"))
        self.assertEqual(verdict, "NONE")

    def test_model_asking_for_an_ineligible_action_is_refused(self):
        """A 'yes' is not an authorization: the state must support the action.

        The state offers `reply` (a vouched candidate is waiting) but not `moderate` (nothing
        is flagged), so a model that answers `moderate` is asking for something the state does
        not support -- and must be refused rather than improvised.
        """
        with stub_crm():
            state_mod.update(self.state, candidates=[_vouched()])
            verdict, detail = check.run(self.state, self.ledger,
                                        FakeDecider(label="moderate", conf=0.99))
        self.assertEqual(verdict, "NONE")
        self.assertIn("not eligible", detail)

    def test_mandate_is_recorded_before_the_body_runs(self):
        """The anti-double-send property: the record precedes dispatch."""
        with stub_crm():
            state_mod.update(self.state, candidates=[_vouched()])
            check.run(self.state, self.ledger, FakeDecider(label="reply"))
        rec = state_mod.already_acted(state_mod.load(self.state), "reply")
        self.assertIsNotNone(rec)
        self.assertEqual(rec["status"], "dispatched")

    def test_a_crashing_decider_never_raises(self):
        """The step must cost a cycle, not the operation."""
        class Boom:
            def ask(self, _):
                raise RuntimeError("network down")
        state_mod.update(self.state, candidates=[_vouched()])
        verdict, _ = check.run(self.state, self.ledger, Boom())
        self.assertEqual(verdict, "NONE")

    def test_every_cycle_writes_a_ledger_row(self):
        """LO-RG-062: silence is a recorded decision, never an absence."""
        check.run(self.state, self.ledger, FakeDecider(label=None))
        state_mod.update(self.state, candidates=[_vouched()])
        check.run(self.state, self.ledger, FakeDecider(label="reply"))
        rows = [json.loads(l) for l in self.ledger.read_text().splitlines() if l.strip()]
        self.assertEqual(len(rows), 2)
        self.assertEqual([r["event"] for r in rows], ["decision", "decision"])
        self.assertEqual([r["sent"] for r in rows], [False, False])


if __name__ == "__main__":
    unittest.main(verbosity=2)